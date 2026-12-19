# Deadbyte Interactive Launcher

Windows PC game hub by **Deadbyte Interactive**. Discover, install, play, verify, repair and update games from a single desktop application. No account or paid distribution server required.

## Player installation

Download **DeadbyteInteractiveLauncher-Setup.exe** from [Releases](https://github.com/timmy-dev/deadbyte-interactive-launcher/releases). Run it and accept the per-user installation. The setup is unsigned; only download from this official repository. Launcher files live in `%LOCALAPPDATA%\Deadbyte Interactive\Launcher`, game files in `%LOCALAPPDATA%\Deadbyte Interactive\Games`. Use Windows Installed Apps to remove the launcher; games remain installed. You can also uninstall games individually in Library. Actual game saves should be stored outside managed install directories.

Open Discover, install BLACKOUT PROTOCOL, then play it from the launcher, Desktop or Start Menu. The launcher checks for updates when it opens and every 15 minutes unless disabled. Updates are visible as an Update button. Play installed games offline. Downloads are staged and SHA-256 verified before replacing the previous game build. The hub's own update downloads the new setup, then restarts into the new client.

## Publisher: publish a new game

1. Export your Windows game to a clean folder containing its Windows executable and its content files. Do not put your signing keys, credentials, saves or development source in the export.
2. Create a **public** release repository under `timmy-dev` (e.g. `my-game-releases`).
3. Run from this source directory:

   ```powershell
   python publisher.py package "C:\Builds\MyGame" "C:\Builds\MyGame-release" my-game 1.0.0 MyGame.exe
   ```

4. On that game repository, create a stable release **v1.0.0**. Upload **every file** from the separate output directory. Publish and confirm GitHub shows SHA-256 digests. A later update uses a new version/tag, never overwrites an old release. The manifest's per-file hashes let the launcher download only changed files; unchanged files are copied to the transactional stage locally.
5. Add the game to the hub's `catalog.json` (edit via GitHub or use the helper below). Commit to `main`.

   ```powershell
   python publisher.py catalog my-game "MY GAME" timmy-dev/my-game-releases MyGame.exe --genre "ADVENTURE" --description "A new Deadbyte adventure"
   ```

Players see the new entry when the catalog refreshes. The existing BLACKOUT PROTOCOL v0.10.1 uses its official single-executable release asset; future releases can upload `deadbyte-manifest.json` and payload files without changing the hub. Keep the entrypoint path stable, because game desktop shortcuts target that file directly. Games must store saves/config outside the managed installation directory.

## Launcher release

Edit `VERSION` in engine.py, test, push to main, and run the GitHub Actions workflow **Build and publish Windows launcher**. It builds the Windows one-file installer, runs tests and a UI smoke test, then creates a stable release with the canonical setup asset. The workflow needs Actions enabled and contents write permission. Do not overwrite published tags/assets. For a local Windows build, run BUILD-AND-RUN-WINDOWS.cmd with Python 3.12 installed, or use the PyInstaller command from the workflow.

## Security / hosting limits

This early version trusts the public catalog and release repositories under the owner `timmy-dev`, HTTPS, and GitHub-provided SHA-256 digests. The downloads are verified, but the launcher and game executables are not independently Authenticode-signed. Enable GitHub 2FA; protect the main branch and use reviewed releases. Do not distribute private tokens in releases or catalog files. No player credentials, telemetry, cloud saves, payments, multiplayer relay or dedicated game server are implemented. GitHub release hosting has service limits; evaluate a content distribution backend if the studio grows.

## Tests

Run `python -m unittest -v`. The tests cover legacy install, incremental file updates, integrity verification/repair, failure preservation, cancellation, path rejection, version comparison, catalog validation and publisher packaging. A packaged Windows UI smoke test runs in CI. Full native install, desktop shortcuts, live downloads, and cross-PC play testing remain release acceptance checks.
