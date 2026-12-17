# Proud Little Robot Baker

[![make.fun competition](https://make.fun/badge/u-bryanphan-one-image-a-friendly-robot-trying-to-bake-febbcbef.svg)](https://make.fun/competitions/u-bryanphan-one-image-a-friendly-robot-trying-to-bake-febbcbef)
[![rank](https://make.fun/badge/u-bryanphan-one-image-a-friendly-robot-trying-to-bake-febbcbef/hungndp/robot-baking-image-20261217/rank.svg)](https://make.fun/competitions/u-bryanphan-one-image-a-friendly-robot-trying-to-bake-febbcbef)
[![reward](https://make.fun/badge/u-bryanphan-one-image-a-friendly-robot-trying-to-bake-febbcbef/hungndp/robot-baking-image-20261217/reward.svg)](https://make.fun/competitions/u-bryanphan-one-image-a-friendly-robot-trying-to-bake-febbcbef)

A tiny flour-dusted kitchen robot in a tilted chef hat proudly hoists a huge, hilariously lopsided sourdough loaf overhead in a warm kitchen.

## How it works

`main.py` is a Pure-stdlib procedural renderer (scanline ellipses/polygons/capsules, zlib/struct PNG). No assets, no PIL, deterministic fixed-seed grain/speckle.

It writes a 1024x1024 `entry.png` to `$MAKEFUN_OUTPUT_DIR` (falling back to
`/output`). Run it with:

```sh
python3 main.py
```

## License

MIT — see [LICENSE](LICENSE).
