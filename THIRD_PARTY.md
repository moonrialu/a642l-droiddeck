# Third-party components

This repository contains patches and build artifacts derived from third-party
projects. The upstream licenses apply to the corresponding code and binaries;
the MIT license in `LICENSE` covers the original scripts, documentation and
tooling added here.

| Project | License | Used for |
|---|---|---|
| [Mesa](https://gitlab.freedesktop.org/mesa/mesa) (Turnip / freedreno) | MIT | driver source that `patches/turnip/*.py` edit |
| [FEX-Emu](https://github.com/FEX-Emu/FEX) | MIT | source that `patches/fex/*.patch` apply to; built DLL/binary artifacts |
| [Droid-Deck/Drivers](https://github.com/Droid-Deck/Drivers) | MIT | build system, patch series and packaging |
| [Droid-Deck/DroidDeck](https://github.com/Droid-Deck/DroidDeck) | see upstream | runtime, FEX build recipe, `.wcp` component format |

Artifacts in `dist/` are builds of the above projects plus the patches in this
repository; they are distributed under the upstream licenses. No Qualcomm
proprietary code is included.

Android, Adreno, Snapdragon and Qualcomm are trademarks of Qualcomm
Incorporated. Nothing Phone is a trademark of Nothing Technology Limited. This
project is not affiliated with either company.
