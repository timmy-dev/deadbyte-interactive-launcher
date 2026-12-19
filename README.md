# Deadbyte Interactive Launcher

Windows PC game hub by **Deadbyte Interactive**. Discover, install, play, verify, repair and update games from a single desktop application. No account or paid distribution server required.

## Player installation

[Download Deadbyte Interactive Launcher](https://github.com/timmy-dev/deadbyte-interactive-launcher/releases/latest/download/DeadbyteInteractiveLauncher-Setup.exe)

Run the unsigned Windows x64 setup for your Windows account. Choose **Yes** to include BLACKOUT PROTOCOL. Campaign and bot practice are available. Private Epic play requires separate developer configuration.

Open Library to play, verify files, repair or remove games. Game shortcuts open through the launcher. You can also uninstall managed games from Windows Installed Apps. Remove all managed games before removing the launcher.

The launcher checks for new releases at startup and optionally every 15 minutes. Select **Update & restart** for the launcher or **Update** for an individual game. Close the game first. The launcher checks SHA-256 digests before installing updates.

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

Players see the new entry when the catalog refreshes. BLACKOUT PROTOCOL v0.12.0 uses a manifest and individual payloads. Games must store saves/config outside the managed installation directory.

## Launcher release

The v0.2.0 release asset is the combined Windows preview. Use the release asset for installation. The original standalone launcher build workflow does not package the bundled game.

## Security / hosting limits

This early version trusts the public catalog and release repositories under the owner `timmy-dev`, HTTPS, and GitHub-provided SHA-256 digests. The downloads are verified, but the launcher and game executables are not independently Authenticode-signed. Enable GitHub 2FA; protect the main branch and use reviewed releases. Do not distribute private tokens in releases or catalog files. No player credentials, telemetry, cloud saves, payments, multiplayer relay or dedicated game server are implemented. GitHub release hosting has service limits; evaluate a content distribution backend if the studio grows.

## Tests

Run `python -m unittest -v`. The tests cover legacy install, incremental file updates, integrity verification/repair, failure preservation, cancellation, path rejection, version comparison, catalog validation and publisher packaging. A packaged Windows UI smoke test runs in CI. Full native install, desktop shortcuts, live downloads, and cross-PC play testing remain release acceptance checks.
