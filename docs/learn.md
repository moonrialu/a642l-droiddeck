# Entendendo Turnip, Mesa e ARM

Este documento é uma introdução para quem não é da área de drivers. Ele explica
onde cada peça se encaixa, o que mudou no Turnip entre 2021 e 2026 e, o mais
importante para este repositório, **como o driver inventa uma feature que o
hardware não tem**.

## 1. O lugar de cada peça

Quando um jogo roda no DroidDeck, existe uma pilha:

```
Jogo (x86-64, Direct3D/Unity)
   │  FEX  → traduz CPU x86 para ARM64 (JIT)          ← camada de CPU
   │  DXVK → traduz Direct3D 11 para Vulkan           ← camada de API
   ▼
Vulkan (o "contrato" que o jogo usa para falar com a GPU)
   ▼
Turnip  ← driver Vulkan open-source (Mesa)            ← camada de GPU
   ▼
Kernel (KGSL/MSM) → comandos para a GPU
   ▼
Adreno 642L
```

- **Driver de GPU** é o tradutor entre o contrato (Vulkan) e o hardware. Ele
  decide como desenhar, quando compilar shaders, como organizar memória.
- **Mesa** é o projeto que reúne esses drivers no mundo open-source. Não é um
  emulador; é uma coleção de implementações de OpenGL/Vulkan.
- **Turnip** é o driver Vulkan da Mesa para Adreno. **Freedreno** é o irmão
  dele para OpenGL. Os dois compartilham o compilador de shader (`ir3`) e a
  representação intermediária (`NIR`).

No Android a Qualcomm fornece um driver fechado (o "blob"). O Turnip existe
porque esse blob para de ser atualizado quando o celular sai de linha, e porque
a comunidade consegue corrigir coisas que a Qualcomm ignora. No nosso caso, é o
que permite rodar DXVK com o 642L.

## 2. Por que "Mesa no ARM" é diferente de "Mesa no PC"

| No PC (AMD/Intel/NVIDIA) | No ARM/Adreno |
|---|---|
| GPU tem VRAM dedicada | **UMA**: GPU e CPU dividem a mesma RAM (no nosso caso, 7,4 GB) |
| Drivers têm documentação | Adreno foi **engenharia reversa**; bugs de hardware exigem workarounds |
| Renderização "direta" é o normal | Adreno é **tile-based**: desenha em azulejos (GMEM) ou direto na RAM (sysmem) |
| Firmware/BIOS padronizados | Kernel Android (KGSL) + firmware da GPU variam por aparelho |

O modelo de azulejos é importante: a GPU renderiza um pedaço da tela por vez
numa memória pequena e rápida (GMEM) e só no fim despeja na RAM. Isso economiza
banda de memória (o recurso mais escasso no celular), mas exige que o driver
decida **quando** usar GMEM e **quando** usar sysmem. Essa decisão é uma das
maiores fontes de performance — e de regressão — no Turnip.

## 3. A evolução do Turnip, 2021 → 2026

Resumo do retrospectivo de Danylo Piliaiev (Igalia, setembro de 2026):

| Ano | Marco |
|---|---|
| **2021** | Turnip mal rodava jogos simples; testes com DXVK eram feitos gravando chamadas Vulkan no PC e "replayando" no celular. Começa a integração com Perfetto/`u_trace` para medir performance. |
| **2022** | Vulkan 1.1 conformante; **LRZ** (Low-Resolution-Z) vira prioridade; muitos *GPU hangs*, alguns derrubando o SoC inteiro; chega Vulkan 1.3. |
| **2023** | Suporte à geração **Adreno 7xx**; ferramentas de debug (rddecompiler, replay de command stream) aceleram o ciclo. |
| **2024** | **Vulkan 1.4 conformante no a7xx** (day-1); suporte a **preempção** (essencial para VR); muitos jogos AAA corrigidos. |
| **2025** | Extensões de VR (fragment density map etc.), Half-Life: Alyx como caso de teste; comparação **draw-by-draw** contra o driver da Qualcomm; CI noturno com centenas de frames de jogos para pegar regressão visual e de performance. |
| **2026** | Foco em performance: **LRZ** muito melhorado, microbenchmark próprio (`gpu-ratemeter`), correções para D3D12 via VKD3D, erratas de hardware descobertas com bissecção de submissions. Steam Frame impulsiona tudo. |

Duas lições desse histórico:

1. **Conformidade Vulkan não é performance.** O driver pode passar em todos os
   testes e ainda ser lento; por isso existem CI de performance e comparação
   com o blob.
2. **O maior ganho de performance quase nunca é "uma feature nova"**: é fazer o
   hardware usar o caminho rápido que ele já tem (LRZ, tiling, cache) sem
   quebrar a imagem.

## 4. De onde vem a performance no Turnip

### 4.1 LRZ — o item mais importante

LRZ é um "depth buffer em baixa resolução". Antes de rasterizar, a GPU monta um
mapa grosseiro de profundidade. Se um triângulo está atrás do que já foi
desenhado naquele bloco, ele é descartado **antes** de rodar o pixel shader. É
como uma planta baixa que diz "aqui já tem parede, não precisa pintar atrás".

O problema: LRZ tem dezenas de restrições. Se o shader escreve profundidade, usa
`discard`, faz certas operações, o driver precisa **desligar** o LRZ naquele
render pass — e a performance cai muito. O retrospectivo é explícito: LRZ total
ou parcialmente desabilitado é a causa mais comum de performance ruim,
especialmente em VR. Grande parte do trabalho de 2025-2026 foi habilitar LRZ em
mais casos com segurança (`fast-clear`, `feedback`, precisão, caches).

No 642L (a6xx gen4) o LRZ existe e o Turnip usa. Se um jogo específico estiver
estranho, `TU_DEBUG=nolrz` desliga — útil para diagnóstico, ruim para
performance.

### 4.2 Tiling (GMEM) vs sysmem, e o autotune

O Turnip escolhe por render pass entre GMEM e sysmem com um **autotune**:

- `bandwidth` (padrão): estima banda de memória nos dois modos;
- `profiled`: mede o tempo real e aprende qual é melhor (mais preciso, mais
  variância);
- `prefer_gmem` / `prefer_sysmem`: força um modo.

Isso existe porque a resposta certa depende do jogo: muito overdraw e poucos
draws → GMEM; muitos draws pequenos → sysmem. É um exemplo de "fallback" no
sentido de **caminho alternativo**, não de emulação.

### 4.3 Compilador de shaders (`ir3` + NIR)

Todo shader Vulkan/SPIR-V é traduzido para NIR (representação intermediária do
Mesa) e depois para o ISA do Adreno. O trabalho aqui é: menos instruções, menos
registradores, menos spills, melhor agendamento. É o tipo de ganho que não
aparece em lista de features, mas aparece em FPS. Foi citado como frente
importante em 2026.

### 4.4 Bindless, draw states e pipeline

O Adreno usa descritores "bindless" (arrays de texturas/imagens em memória,
indexados pelo shader) e "draw states" (blocos de estado reaproveitados entre
draws). O Turnip empacota estado para reduzir comandos enviados à GPU. Menos
overhead de CPU e de command processor = mais FPS, especialmente com muitos
draw calls (DXVK).

### 4.5 Preempção

Em VR (e em compositores gráficos), o sistema precisa **interromper** o jogo no
meio de um frame para o compositor desenhar. Sem preempção, você perde frames e
sente náusea. O Adreno permite preempção em dois pontos (draw/dispatch no
sysmem, tile no GMEM); implementar isso corretamente foi um marco de 2024.

### 4.6 CI e comparação com o driver da Qualcomm

O time montou CI noturno com **600+ frames de jogos** em várias configurações
(DXVK fixo, tiling forçado, upstream, UBSan). Também fizeram uma comparação
draw-by-draw contra o driver da Qualcomm, com contadores de performance, para
achar onde o Turnip estava perdendo. Isso é o que separa "driver que funciona"
de "driver competitivo".

### 4.7 Uma otimização que falhou

O retrospectivo menciona **concurrent binning** (o hardware monta a visibilidade
dos tiles em paralelo com o desenho): era para ser um grande ganho, mas "não
entregou performance" e virou uma história triste. Vale como lembrete: nem toda
feature de hardware ajuda no mundo real.

## 5. Como se "inventa" uma feature que o hardware não tem

Existem quatro estratégias, da mais barata à mais cara.

### (a) Rebaixar para instruções equivalentes (lowering)

O compilador traduz uma operação cara para uma sequência de instruções que o
hardware tem. Exemplo: uma operação de 64 bits vira duas de 32; um formato de
textura vira outro.

### (b) Emular com descritores/instruções existentes

**8-bit storage** é o exemplo do nosso build. O a6xx não tem "acesso nativo a
bytes em SSBO". Mas tem:

- uma instrução `isam.v` que lê de um descritor de buffer;
- a possibilidade de descrever o buffer como `R8_UINT` (array de bytes);
- `ldib`/`stib` (load/store de imagem) no NIR para carregar/guardar bytes.

Então o Turnip expõe `VK_KHR_8bit_storage` e traduz cada acesso de 8 bits para
essas instruções. Funciona, mas **não é o caminho nativo do a7xx** — é emulação.
Por isso:

- é opt-out (`FD_DEV_FEATURES=storage_8bit=0`);
- ainda precisa ser validado com um workload real;
- pode ter custo maior que no hardware que tem o recurso de verdade.

### (c) Emular com compute shader

**Mesh shaders** são o caso mais famoso no DroidDeck. Nenhum Adreno tem mesh
shader nativo. O patch `linux/0001-tu-mesh-shader-emulation.patch` implementa
`VK_EXT_mesh_shader` **usando compute shaders**: o driver transforma o pipeline
de mesh/task em dispatches de compute que geram os primitivos.

É uma emulação inteligente, mas:

- só existe no driver **Linux** do DroidDeck, não no Android;
- em alguns jogos o caminho emulado é **mais lento** que o caminho tradicional;
- por isso as builds para a6xx/a7xx evitam expor mesh shaders: expor a extensão
  faria o jogo escolher o caminho emulado e piorar.

Isso é uma decisão de engenharia importante: **expor uma feature emulada pode
ser pior do que não expor**, porque o jogo confia que ela é rápida.

### (d) Fallback fora do driver

- **Zink**: implementa OpenGL em cima de Vulkan. Se o driver OpenGL nativo é
  ruim, você usa o Vulkan (Turnip) por baixo.
- **llvmpipe**: rasterizador em software, para quando não há GPU utilizável.
- **DXVK/VKD3D**: traduzem Direct3D para Vulkan (é o que o DroidDeck usa).
- **FEX**: traduz CPU, não GPU. É outra camada.

E, quando não dá para emular, o driver simplesmente **não expõe** a feature. É o
caso de ray tracing, VRS, image processing, mesh shader nativo, UBWC em UAV,
atômicos 64-bit, linhas largas e Vulkan 1.4 no a6xx.

## 6. O que isso significa para o 642L

| Recurso | Situação | Estratégia |
|---|---|---|
| Vulkan 1.3 | nativo | conformante no a6xx |
| Vulkan 1.4 | impossível | a6xx para no 1.3 (a7xx é 1.4) |
| LRZ | hardware | usado; desligar só para diagnóstico |
| 8-bit storage | **emulado** | descritor `R8_UINT` + `isam.v`; opt-out |
| Mesh shaders | **emulado só no Linux** | compute; não exposto no Android |
| Ray tracing / VRS | impossível | não existe no silício |
| UBWC em SSBO | impossível | só imagens/color/depth |
| 5 descriptor sets | limite de hardware | Turnip reserva 1, expõe 4 |
| Clock máximo | 450-550 MHz nesta unidade | PWR_MAX remove a relutância do governor, não o teto |

O patch `patches/turnip/a642l_support.py` faz duas coisas: dá nome correto ao
chip (`0x06030500`) e liga a emulação de 8-bit storage. O
`patches/turnip/kgsl_pwr_max.py` é outra natureza: não é emulação, é **pedir ao
kernel** que mantenha a GPU no nível máximo de potência enquanto o contexto está
ativo.

E o gargalo que encontramos no Hollow Knight **não era GPU**: era o jogo preso
nos núcleos A55. Vale repetir isso porque é comum confundir camadas: FEX/JIT
afeta CPU; Turnip afeta GPU; os dois se somam, mas são independentes.

## 7. Como acompanhar e medir

- **Mesamatrix** (mesamatrix.net): matriz de extensões por driver.
- **`freedreno_devices.py`** no código do Mesa: lista de chips suportados.
- **Perfetto + `u_trace`**: trace de render passes, draws e tempo de GPU no
  Turnip.
- **`TU_DEBUG`**: `sysmem`, `gmem`, `nolrz`, `noconcurrentresolves`, etc.
- **`TU_AUTOTUNE_ALGO`**: comparar `bandwidth` vs `profiled` num jogo.
- **`FD_DEV_FEATURES`**: ligar/desligar features emuladas (ex.:
  `storage_8bit=0`).
- **CI do Droid-Deck/Drivers**: cada release lista os commits do Mesa e os
  patches aplicados.
- **Blog do Igalia** e **Phoronix**: o que está mudando em cada ciclo do Mesa.

## 8. Roteiro de estudo sugerido

1. **Ler o retrospectivo do Igalia** (link abaixo). É a melhor visão de conjunto
   que existe.
2. **Ler a doc do Freedreno** (arquitetura, LRZ, autotune, cache hierarchy).
   Entender GMEM/sysmem e LRZ é 80% do modelo mental.
3. **Olhar `freedreno_devices.py`** e comparar a6xx gen4 com a7xx: a diferença
   de `GPUProps` mostra exatamente o que é hardware e o que é emulação.
4. **Experimentos no aparelho**:
   - `TU_AUTOTUNE_ALGO=profiled` vs `bandwidth` no Hollow Knight;
   - `FD_DEV_FEATURES=storage_8bit=0/1` para ver se há diferença mensurável;
   - `TU_DEBUG=nolrz` só para confirmar que o LRZ está ativo (deve piorar).
5. **Ler um patch de emulação** de ponta a ponta (o de mesh shader do DroidDeck
   é um bom exemplo) para ver como uma feature "inventada" é implementada.

## Fontes

- Danylo Piliaiev (Igalia), *Turnip's evolution over the years* (set/2026):
  https://blogs.igalia.com/dpiliaev/turnip-my-5y-retrospective/
- Mesa docs, *Freedreno / Turnip* (arquitetura, LRZ, autotune, debug):
  https://docs.mesa3d.org/drivers/freedreno.html
- Droid-Deck/Drivers, README e patch set (mesh shader via compute, etc.):
  https://github.com/Droid-Deck/Drivers
- Collabora, *Mesa on Android: Turnip, SkiaVK and Cuttlefish in CI*:
  https://www.collabora.com/news-and-blog/news-and-events/mesa-on-android-how-we-brought-turnip,-skiavk,-and-cuttlefish-to-ci.html
- Igalia, *Turnip: Improving performance without compromising correctness*:
  https://www.igalia.com/downloads/slides/DanyloPiliaev-TurnipImprovingPerformanceWithoutCompromisingCorrectness.pdf
- Este repositório: https://github.com/moonrialu/a642l-droiddeck
