# From soccer clips to motion

## Mac reconstruction setup

The portable checks require no RGB MoCap installation. For a **new Apple Silicon checkout** with no existing installation, follow the [macOS prerequisites](https://github.com/toyxyz/toyxyz_RGBMocap/blob/95ae468e908861236e6a5bd6a15869b252429833/docs/MACOS.md) and install the tested revision from the repository root.

```sh
git clone --branch macos_support https://github.com/toyxyz/toyxyz_RGBMocap.git tools/RGBMoCap
git -C tools/RGBMoCap checkout --detach 95ae468e908861236e6a5bd6a15869b252429833
(cd tools/RGBMoCap && ./install.sh)
tools/RGBMoCap/RGBMoCapCLI.sh models list --workflow flowhmr
```

Use RGB MoCap's Model Manager to prepare the FlowHMR checkpoint and configuration, tracking models and [registered body files](flowhmr/README.md). For moving cameras, import `vggt_omega_1b_512.pt` as `flow_vggt`. Check the CLI's `missing_models` list on a dry run before starting inference. The dry run can succeed even when a file is missing.
