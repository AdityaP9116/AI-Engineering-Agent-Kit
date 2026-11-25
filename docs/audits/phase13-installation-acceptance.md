# Phase 13 installation and recovery acceptance

Phase 13 establishes the local installation, adoption, registration and recovery path. The 0.4.1 candidate is for review. The next implementation milestone is Phase 14 after acceptance of this change. [v1.0 plan](../release-v1.md)

## User-facing changes

- The installation guide uses an exact, reviewed offline wheel with Python 3.12, PATH verification, a credential-free Git setup and an explicit registration preview.
- Conflicting adoption names the affected files and points to `--show-file`. New project settings are published after adapters. A rejected adoption leaves no new settings, adapters or database. During interrupted adapter publication, complete files may already exist, but project settings and the local store are still absent. A fresh preview resumes the additive work.
- A malformed project TOML file produces a concise diagnostic naming `.aek/project.toml` without echoing its contents. [Installation and troubleshooting](../installation.md)
- Central management distinguishes the executable from project-managed files and documents the ownership, backup, resume and rollback sequence. [Central management](../central-management.md)
- The existing integration report separates executable presence, project configuration, authorization requirements and qualification. Core, Full and Custom use the existing project and host settings. The canonical release plan now defines standalone modules, composable recipes and independent execution depth for later phases. [Capability configurations](../central-management.md#capability-configurations) · [Modular release plan](../release-v1.md#product-configuration-and-workflow-model)

## Artifact provenance and exact setup

The previous executable was 0.4.0 built offline from the unchanged reviewed source at `8bca467b9e9354fda84afb2b8a7a11b8c942a8f0`. There is no claim that this is a downloaded or separately published wheel. The candidate was built as 0.4.1 with the Phase 13 runtime changes. Both builds used the repository's build configuration and produced a wheel and source distribution. Ubuntu's locally installed uv 0.13.6 emitted a build-backend version warning and completed both builds. CI uses the repository's pinned uv setup.

| Platform and Python | 0.4.0 wheel SHA-256 | Tested 0.4.1 wheel SHA-256 |
| --- | --- | --- |
| Windows, 3.12.14 | `97b3001b3c5e1090a090af6716d1b5d48fd19450db8f5674fc651d6ff610bbb0` | `051fb221505b1155bd52beccc4a50ab070550e98b225878e89ca013ffdbe0eed` |
| Ubuntu WSL2, 3.12.3 | `268a5daa7e27849de3e637fee9efe88627304e255f87cc37c27326c84f10439f` | `dbfd60f48117bdd96bc3241b4d873d60c7826331a26e35d62bdf3b44b1d6f016` |

The supported setup commands are `uv tool install --offline --python 3.12 PATH_TO_WHEEL` and `aek --version`. Add `uv tool dir --bin` to PATH as shown for the target OS. To replace the installed executable with a reviewed wheel, add `--force`. The fixture uses isolated uv tool directories and an isolated AEK home. It selects the same installed Python 3.12 by its executable path, with uv Python downloads disabled.

Repeat the walkthrough with the two reviewed wheels from a Python 3.12 shell.

~~~console
python examples/installation_recovery.py PATH_TO_0_4_0_WHEEL PATH_TO_0_4_1_WHEEL
~~~

## Cross-platform results

Both platforms exercised conflict-safe adoption and registration under 0.4.0, and a fresh 0.4.1 Git project. The previous executable recorded a proposed decision, completed and verified workflow, task-bound handoff and project record. Its custom policy and settings were compared byte for byte. The same OS-local user home held two distinct registrations, and the fresh project's handoff list was empty.

The installed candidate distinguished a fresh Core checkout (Graphify and Serena disabled) from a Custom checkout that selected Graphify. Both exercised local paths without integration activation. The read-only status retained an explicit Notion authorization boundary and reported Graphify as unqualified even in the configured checkout. Full is a documented configuration whose integrations require independent qualification.

The candidate preview contained exactly two updated bundled initialization skills. An invalid digest left both files intact. The fault fixture deliberately exited the installed candidate process after one real file publication. The normal CLI then found a committed pending journal and resumed with the original digest. Both files matched the approved hashes. Approved rollback restored both old files. With writers stopped, copying back the matching private-store backup restored the exact project records. The 0.4.0 executable was then reinstalled separately and validated the rolled-back checkout.

The first Windows restoration attempt exposed an open SQLite reader in the qualification script. The final script explicitly closes it before renaming the fixture store. It does not change product locking behavior. The exercised migration covers 0.4.0 to this candidate and the documented stopped, matching restore. It does not generalize to other historical schemas, concurrently edited backup files or remote integration state.

## Release checklist evidence

Phase 13 supplies the local install and new/existing repository evidence, versioned update and recovery walkthrough, independent local record preservation, and a practical dependency and conflict guide. Native host discovery and end-to-end integration claims still require their own later evidence. No provider credentials, authenticated pilot or benchmark changes were involved. [Phase 11 closeout](phase11-closeout.md)
