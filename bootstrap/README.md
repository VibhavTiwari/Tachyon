# Bootstrapping Tachyon

A compiler written in its own language needs one working compiler to start. This directory contains the ARM64 macOS executable `tachyon-arm64` and its SHA-256 digest. It is a native compiler, built from the same Tachyon sources as this first self-hosted revision. It is not a universal binary or a notarised application.

## Where the first executable came from

The earlier compiler was extended temporarily with checked word and byte storage, bit operations, string bytes, standard streams and process exit. That bridge compiled the first Tachyon implementation. The resulting ARM64 executable then took over the build. Subsequent compiler revisions were built using Tachyon itself. The bridge is unnecessary for builds from this checkout.

The first seed was built and run under ARM64 instruction emulation with Darwin system calls modelled on a Linux host. The development and production compilers each reproduced the same production executable. Native macOS loading, signing policy and performance are separate checks. Run `./bin/tachyon test` on Apple Silicon to exercise them, and `./tools/bench-mac` to measure speed.

## Rebuild

```sh
./tools/bootstrap --verify
cmp bootstrap/tachyon-arm64 build/tachyon
```

The second command checks that a checkout with the original seed sources reproduces that seed. A later compiler change can legitimately produce a different binary. The build script always uses a fresh temporary directory and installs the second build only after the requested checks pass.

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
