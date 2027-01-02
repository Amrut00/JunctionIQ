# Using JunctionIQ

[Overview](README.md) · [Research history](PROGRESS.md)

## Installation

Use Windows x64, Python 3.13 (tested with 3.13.2), Node.js 24 or 26 with npm 11, Git and a recent Chrome browser. Use the Python installer’s launcher and a Node installer that includes npm. The app uses local processes and loopback ports. Internet access is needed to download dependencies. No GPU, paid API or account is required.

Run the following in PowerShell. Begin in a folder where you want to create the project.

```powershell
git clone https://github.com/Amrut00/JunctionIQ.git
Set-Location JunctionIQ
py -3.13 -m venv .venv
$py = '.\.venv\Scripts\python.exe'
& $py -m pip install --only-binary=:all: -r requirements.txt
& $py -m pip check
```

### SUMO

Use the official 1.29.0 Windows wheel as a portable distribution. The simulation resolves binaries under the repository’s `tools` folder. A global SUMO installation alone is insufficient. Run once from the project root.

```powershell
New-Item -ItemType Directory -Force tools | Out-Null
$release = Invoke-RestMethod https://pypi.org/pypi/eclipse-sumo/1.29.0/json
$wheel = $release.urls | Where-Object filename -eq 'eclipse_sumo-1.29.0-py3-none-win_amd64.whl'
if (!$wheel) { throw 'Windows wheel missing' }
curl.exe -fsSL $wheel.url -o tools/sumo.whl
$expected = '80BC2658C15D3FAF38928E909642262FE6B6CB7E1651C5C0805437AE4437BB8B'
if ((Get-FileHash tools/sumo.whl).Hash -ne $expected) { throw 'Checksum mismatch' }
& .\.venv\Scripts\python.exe -m zipfile -e tools/sumo.whl tools/1.29.0
& .\tools\1.29.0\sumo\bin\sumo.exe --version
& .\tools\1.29.0\sumo\bin\netconvert.exe --version
```

Keep SUMO, TraCI and sumolib on the same release. The backend builds a temporary network from the tracked [junction inputs](scenarios/four_way) at startup.

### Frontend

```powershell
Push-Location frontend
npm.cmd ci
Pop-Location
```

This completes the standard installation. Simulation starts with Fixed Timer and also supports Traffic Responsive, Adaptive Priority and Congestion Aware. Smart Cyclic is available in Compare. Analytics, exports and published benchmark tables work without neural dependencies.

## Optional AI

To enable **AI V3.1-B — Expert Guided** in Simulation and Compare, stop the backend and run these commands from the repository root. The model runs locally on CPU.

```powershell
& .\.venv\Scripts\python.exe -m pip install torch==2.11.0 --index-url https://download.pytorch.org/whl/cpu
```

Download the [model-v1.0.0 installer](https://github.com/Amrut00/JunctionIQ/releases/download/model-v1.0.0/Install-Model.ps1) and verify its SHA-256 before running it. This block does both.

```powershell
$release = 'https://github.com/Amrut00/JunctionIQ/releases/download/model-v1.0.0'
New-Item -ItemType Directory -Force outputs | Out-Null
$installer = '.\outputs\Install-Model.ps1'
Invoke-WebRequest -UseBasicParsing "$release/Install-Model.ps1" -OutFile $installer
if ((Get-FileHash $installer -Algorithm SHA256).Hash -ne '964e4e7e501747db91b34001c2494de667bd485aa3fe01d75f8bd4ed6587a32a') {
    throw 'Installer checksum mismatch'
}
& $installer
```

The installer verifies the model before moving it to `outputs/imitation445/B-123/best.pt`. It preserves either verified B-123 checkpoint. If a download stops, rerun the block. If the file is unrecognized, move it to a backup location first.

### Manual installation

If local policy blocks scripts, install PyTorch as above and download [best.pt](https://github.com/Amrut00/JunctionIQ/releases/download/model-v1.0.0/best.pt) from the [GitHub Release](https://github.com/Amrut00/JunctionIQ/releases/tag/model-v1.0.0). Save it as `best.pt` in the repository root and run the following. The command checks the 499,605-byte export against the [published checksum](https://github.com/Amrut00/JunctionIQ/releases/download/model-v1.0.0/SHA256SUMS.txt) and refuses to overwrite an existing model.

```powershell
$file = Get-Item -LiteralPath .\best.pt -ErrorAction Stop
$sha = '93b36e77a712e87beae598997bb4e1ec09c0508be251921d2d5035adddd5f485'
if ($file.Length -ne 499605 -or (Get-FileHash $file.FullName -Algorithm SHA256).Hash -ne $sha) {
    throw 'Model verification failed. Download best.pt again.'
}
$dir = New-Item -ItemType Directory -Force outputs/imitation445/B-123
[IO.File]::Move($file.FullName, (Join-Path $dir.FullName 'best.pt'))
```

Start the backend and refresh the dashboard. Select **AI V3.1-B — Expert Guided** and open **Decisions** during playback. Each episode has independent detector history. The policy reviews legal choices at eligible whole seconds. A single legal action bypasses inference. Scores are uncalibrated logits. The safety supervisor authorizes transitions.

## Launch

Open two PowerShell terminals at the project root. Keep both running.

**Terminal 1 · simulation backend**

```powershell
& .\.venv\Scripts\python.exe -m uvicorn junctioniq.api.main:app --host 127.0.0.1 --port 8000 --workers 1 --ws websockets-sansio --timeout-graceful-shutdown 5
```

**Terminal 2 · dashboard**

```powershell
Set-Location frontend
npm.cmd run dev
```

Open `http://127.0.0.1:5173`. Wait for **SUMO connected**. The default URL configuration is in [the environment example](frontend/.env.example). Use Ctrl+C in each terminal when done.

## Explore the dashboard

1. **Simulation** · Choose a scenario, controller, seed and duration. Try Heavy with seed 42 and 900 seconds. Play at up to 20×, pause or step by half a second. Changes to setup start a fresh shared episode. Other browser tabs on this server see the same live run.
2. **Overview** · Inspect queues and recent history. Click a vehicle for its journey, a lane for its group, or Shift-click for an approach. Pan and zoom, fit the network or use fullscreen. Settings enables diagnostic overlays. Drag the sidebar divider or use arrow keys. Double-click to restore its width.
3. **Decisions** · Inspect requests, executed actions, restrictions and history. A switch starts yellow before clearance. The controller cannot bypass these intervals. The service target applies to detected approaches. A vehicle can still wait through multiple greens.
4. **Analytics** · Compare lanes, approaches, movements and vehicle classes. Examine cumulative stops, uninterrupted waits, missed greens, warnings and trends. Expand the report and export JSON or CSV before resetting or closing the server.
5. **Controls** · Change arrival rates, pause arrivals, inject vehicles or schedule a surge. Playback speed changes wall-clock pacing. Demand edits affect the current episode.
6. **Compare** · Choose two different controllers. Apply seed and duration, then play or step both together. The matching hash covers planned departures. Congestion can change actual insertion times. Review B minus A differences, charts and exports. Leaving the workspace releases the pair.
7. **Benchmarks** · Start with the published independent evaluation. Select a profile, direction and measure. Expand scenario savings and waiting distributions. Historical validation and development results use different panels. The [final summary](frontend/src/final_summary.json) is bundled with the client. The backend serves the published development comparison when local studies are absent.

## Troubleshooting

- **SUMO fails to start** · Check both executable paths above and the pinned Python packages. Allow local TraCI sockets. Run one backend worker only.
- **Dashboard disconnected** · Check `http://127.0.0.1:8000/health`, the server logs and ports 8000 and 5173. Refresh after restarting the backend. Keep the server on loopback.
- **AI disabled** · Use the release revision or newer, check the model path and SHA-256 and run `& .\.venv\Scripts\python.exe -c "import torch; print(torch.__version__)"`. Restart the backend and refresh. The application does not substitute another controller.
- **Blank comparison** · Wait for both workers to start. Close stale comparison tabs and reset the pair if necessary. Each pair needs two SUMO processes.
- **Build problems** · From `frontend`, run `npm.cmd ci`, `npm.cmd run typecheck`, `npm.cmd run lint` and `npm.cmd run build`. Use the committed lockfile.
