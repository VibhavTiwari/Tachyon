# Bootstrapping Tachyon

The first build needs a working compiler. This directory contains an ARM64 macOS executable, `tachyon-arm64`, and its SHA-256 digest. The executable has an ad hoc signature. Use a repository revision you trust.

## Seed provenance

The [first self-hosted revision](https://github.com/VibhavTiwari/Tachyon/commit/3758b545a6faa00e9ae8d8f05639dc7e893dbee1) contains the source for this seed. An earlier compiler extended with byte access, bit operations and standard streams built the first version. Tachyon compiled each subsequent version.

The seed was built under ARM64 emulation with modelled Darwin system calls. Development and production builds of the compiler both reproduced the same production executable. Run `./bin/tachyon test` on Apple Silicon to check native loading and signatures.

## Rebuild

```sh
./tools/bootstrap --verify
```

The build script uses a fresh temporary directory and installs the second build only after the requested checks pass. It compares successive builds of the current source. The bundled seed stays pinned across source changes, so its bytes can differ from the current build.

1. Check the seed digest and ask macOS to verify the executable's ad hoc signature.
2. Concatenate `compiler/*.ty` in bytewise filename order under `LC_ALL=C`. The first byte of the input selects a mode. The remaining bytes are source.
3. The seed builds stage one in production mode. Stage one builds stage two from the same input.
4. With `--verify`, stage two builds stage three. The last two files must match exactly, including the signatures. Each stage must pass `codesign --verify --strict`.

A checksum catches a damaged copy. An ad hoc signature checks the image contents. Neither establishes the identity of the publisher. Trust the repository revision before running its executable. A byte-identical rebuild proves repeatability for this input and seed. It cannot prove that the compiler is bug-free.

## Change the compiler

The launcher rebuilds when the compiler sources, seed or build script are newer than the cached executable. After deleting a module or switching to an older checkout, explicitly run `./tools/bootstrap --verify`. To introduce new syntax, use the existing subset to teach the compiler the feature first. Refresh the seed before using the new feature in the compiler itself.

After a verified build and passing tests on a Mac, refresh the seed in a separate change with these commands.

```sh
cp build/tachyon bootstrap/tachyon-arm64
shasum -a 256 <bootstrap/tachyon-arm64 | cut -d' ' -f1 >bootstrap/tachyon-arm64.sha256
./bin/tachyon test
cmp bootstrap/tachyon-arm64 build/tachyon
```

## Compiler protocol

The native executable accepts `d` for development, `p` for production or `c` for checking only. Uppercase `D` and `P` also print statistics to standard error. Successful builds write the complete executable to standard output. Checking writes no executable. Errors go to standard error with a failing exit status. The shell launcher handles filenames, permissions and atomic replacement of output files.

The compiler stores offsets into a bounds-checked workspace. Word offsets refer to eight bytes. Byte offsets refer to one byte. The [syntax guide](../docs/syntax.md#building-tools-in-tachyon) covers these operations. The compiler's scratch storage is released as a unit by the operating system when compilation ends.
