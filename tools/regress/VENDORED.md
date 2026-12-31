# Vendored code

## libmgba (the emulator the tests run on)

| | |
|---|---|
| File | `vendor/mgba-0.10.2.tar.xz` |
| Project | mGBA, by Vicki Pfau and contributors: https://github.com/mgba-emu/mgba |
| Tag, commit | `0.10.2`, `2fb55450610a4d10479a1eed1408f905d79318e3` |
| SHA-256 | `803a416ffd714f49355b834ad72cac3c28117bccdb9c758ba504236af35dd148` |
| License | Mozilla Public License 2.0 (`LICENSE` in the tarball). Third-party parts keep their own notices, in `src/third-party/`. |

Made with:

```
git archive --format=tar --prefix=mgba-0.10.2/ 2fb55450610a4d10479a1eed1408f905d79318e3 -- . ':(exclude)cinema' | xz -9e
```

**What was changed: nothing in any file. One folder is left out:** `cinema/`, mGBA's own picture tests. It holds
about 34 MB of Game Boy test programs (`.gb` files by other authors), which this repo should not carry and the
library does not need. A library built with and without the folder is the same byte for byte.

`setup.sh` checks the checksum, unpacks the tarball under `build/regress/mgba/` (never in the source tree) and
builds a static library from it. Do not distribute a built `gbarun`: the library includes blip_buf (LGPL-2.1),
which adds duties for static binaries. Source only.
