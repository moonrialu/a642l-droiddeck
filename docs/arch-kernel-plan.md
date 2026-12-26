# Plano — Kernel mainline customizado (Arch Linux ARM) e overclock no Nothing Phone (1)

Alvo: **Nothing Phone (1) / Spacewar (SM7325-AE, Snapdragon 778G+, Adreno 642L)**, rodando
**Arch Linux ARM** (sem Android) como console de jogos, com kernel **mainline** customizado e
tentativa controlada de overclock de CPU/GPU.

## 1. Base do kernel (Arch Linux ARM / mainline)

- Fonte: `sc7280-mainline/linux` (fork mainline para SC7280/SM7325) ou o kernel do
  Nura/postmarketOS `linux-postmarketos-qcom-sc7280`, que já possui DTS do `nothing-spacewar`,
  display, GPU (msm/adreno), áudio, Wi-Fi, touch e cpufreq EPSS funcionando.
- **Não** partir do `android_kernel_nothing_sm7325` (5.4): o objetivo é Arch + mainline, sem HAL
  Android.
- Config: partir da config do Nura/sc7280 (ou `defconfig` + fragmentos do dispositivo),
  garantindo:
  - `CONFIG_ARM_QCOM_CPUFREQ_HW=y` (driver `qcom-cpufreq-hw`/EPSS)
  - `CONFIG_DRM_MSM`, Adreno/msm GPU, `CONFIG_QCOM_*`, UFS, touch
  - `CONFIG_MODULES=y` ou módulos embutidos para o initramfs do Arch.
- Firmware: `firmware-nothing-spacewar`, `firmware-qcom-adreno-a660`, Ath11k/QCA e UCM de
  áudio (extraídos dos pacotes do Nura/pmOS) em `/lib/firmware`.
- Boot: `Image.gz` + DTB do `nothing-spacewar` + `boot.img` com `mkbootimg` usando os
  offsets/cmdline do device package; initramfs gerado pelo `mkinitcpio` do Arch com
  `root=PARTUUID=...` e módulos de UFS/QCOM.
- Userspace: Arch Linux ARM aarch64 sem Android/Phosh; boot em console/gamescope; depois
  Steam/FEX/Proton/DXVK.
- Nosso driver Turnip `a4` Linux (glibc) entra como ICD Vulkan (`VK_DRIVER_FILES`) ou
  compilando Mesa do branch `a642l-8bit`.

## 2. Overclock de CPU no mainline

O driver mainline `qcom-cpufreq-hw` lê a LUT da EPSS por hardware e só escolhe o índice
(`perf_state`). O `operating-points-v2` no DTS não adiciona frequências novas: o driver cruza
os OPPs do DT com a LUT e desabilita o que não existe nela.

Frequências stock medidas no aparelho:

| Cluster | Núcleos | Faixa stock |
|---|---|---|
| Silver (A55) | cpu0–3 | 300 – 1.804,8 MHz |
| Gold (A78) | cpu4–6 | 691,2 – 2.400 MHz |
| Prime (A78) | cpu7 | 806,4 – 2.515,2 MHz |

### Fase 1 — kernel stock no Arch

- Compilar o Nura/sc7280 sem patches, gerar `boot.img`, subir Arch e confirmar:
  - `policy0` máx 1.804.800; `policy4` máx 2.400.000; `policy7` máx 2.515.200
  - `vulkaninfo`/Turnip/msm, Wi-Fi, touch, energia.
- Manter sempre o `boot.img` stock para restauração via `fastboot` e **não usar `qbootctl`**
  (risco de hard-brick).

### Fase 2 — diagnóstico da EPSS

- Instrumentar `qcom-cpufreq-hw.c` mainline para logar por domínio: índice, frequência,
  voltagem, `core_count`, `src`/`lval`, e localizar os registradores de freq (`base+0x100`) e
  voltagem (`base+0x200`).
- Testar em build isolado se a LUT aceita escrita (leitura de volta); provavelmente é
  somente leitura/TEE.

### Fase 3 — experimentos de overclock

- **3A — tabela estendida (mais seguro)**: após `qcom_cpufreq_hw_read_lut`, anexar linhas
  extras em `c->table` (estilo hack Pzqqt), controlado por parâmetro de módulo/boot
  (`oc_cpu=0` por padrão):
  - Silver: testar 1.920 / 2.016 / 2.200 MHz
  - Gold: testar 2.572 / 2.649 / 2.745 MHz
  - Prime: testar 2.700 / 2.995 MHz
  - Validar com benchmark real (tempo fixo/ciclos), `scaling_cur_freq` e `dmesg`; se a EPSS
    clampar no máximo stock, descartar como OC cosmético.
- **3B — escrita na LUT da EPSS (OC real, alto risco)**: sobrescrever a linha de topo de um
  cluster por vez (começar pelo Prime 2,7 GHz, depois Gold 2,57, depois Silver 1,92) com
  voltagem +1 passo; ler de volta; testar boot/stress; recuperar com `boot.img` stock se
  travar.

Alvos realistas: A55 ~2,0–2,2 GHz; A78 Gold ~2,6–2,8; Prime ~2,7–3,0. **3,0 GHz em todos os
8 núcleos não é viável** nos A55 (o teto não é térmico, é de projeto/firmware).

### Fase 4 — GPU OC no mainline

- No mainline a GPU usa `msm-adreno`/devfreq com OPPs no DTS/driver; é mais viável que CPU:
  adicionar/ajustar OPPs acima de 550 MHz (ex.: 608/650 MHz) com voltagem do regulador.
- Validar com `devfreq`, `vkmark`/`glmark2` e estabilidade. KonaBess não se aplica ao
  mainline (é para tabela do kernel Android), mas o efeito é o mesmo via DT/devfreq.

### Fase 5 — tuning sem overclock

- `performance`/`schedutil` com `scaling_min_freq` no topo stock; afinidade A78 (jogo) /
  A55 (sistema); zram+zstd, `swappiness`, systemd slices; opcionalmente relaxar thermal
  trips só no build de teste (TEE/LMh ainda podem limitar).
- Ganho principal no Arch: eliminar o stack Android (~2–3 GB de RAM) e o swap thrashing
  observado no Hell Clock (GPU ociosa, CPU saturada, loadavg ~40).

## Entregáveis

- Repositório/pacote do kernel mainline custom para `nothing-spacewar` com patches
  experimentais isolados por flag, config, DTS e script de build.
- `boot.img` stock e imagens de teste flasháveis via `fastboot`; procedimento de restauração
  documentado.
- Relatório com LUT lida, frequências reais alcançadas, benchmarks e conclusão sobre o que a
  EPSS aceita.
- Base Arch Linux ARM + gamescope + Turnip a4 funcionando como console.

## Riscos

- Bootloop/brick recuperável via `fastboot`; **hard-brick** se usar `qbootctl` ou errar
  partição.
- Tensão acima da LUT pode degradar o SoC; 3,0 GHz nos A55 provavelmente não funciona.
- O ganho de CPU pode ser nulo se a EPSS/TEE bloquear escrita da LUT; nesse caso o resultado é
  kernel otimizado + GPU OC + ganho de RAM do Arch.
