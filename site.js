const client = new URLSearchParams(location.search).get("client");
if (["altstore", "sidestore", "livecontainer"].includes(client)) {
  const button = document.getElementById(client);
  button.classList.add("selected");
  button.parentElement.prepend(button);
}

const source = document.getElementById("source");
const copy = document.getElementById("copy");
const status = document.getElementById("copy-status");

copy.hidden = false;
copy.addEventListener("click", async () => {
  status.hidden = false;
  try {
    await navigator.clipboard.writeText(source.value);
    status.textContent = "Source URL copied.";
  } catch {
    source.focus();
    source.select();
    source.setSelectionRange(0, source.value.length);
    status.textContent = "Use your browser’s copy command to copy the selected URL.";
  }
});

const gallery = document.getElementById("screenshot-gallery");
const frames = [...gallery.querySelectorAll("figure")];
const platforms = [...document.querySelectorAll("[data-screenshot-platform]")];
const galleryControls = document.querySelector(".gallery-controls");
const galleryStatus = document.getElementById("screenshot-status");
let activeFrames = [];
let screenshot = 0;

function showScreenshot(index) {
  screenshot = (index + activeFrames.length) % activeFrames.length;
  const active = activeFrames[screenshot];
  for (const frame of frames) {
    frame.hidden = frame !== active;
  }
  const caption = active.querySelector("figcaption").textContent;
  galleryStatus.textContent = `${screenshot + 1} of ${activeFrames.length}`;
  galleryStatus.setAttribute("aria-label", `${galleryStatus.textContent} · ${caption}`);
}

function showPlatform(platform) {
  activeFrames = frames.filter(frame => frame.dataset.platform === platform);
  for (const button of platforms) {
    button.setAttribute("aria-pressed", String(button.dataset.screenshotPlatform === platform));
  }
  galleryControls.hidden = activeFrames.length < 2;
  showScreenshot(0);
}

for (const button of platforms) {
  button.addEventListener("click", () => showPlatform(button.dataset.screenshotPlatform));
}
document.getElementById("screenshot-previous").addEventListener("click", () => showScreenshot(screenshot - 1));
document.getElementById("screenshot-next").addEventListener("click", () => showScreenshot(screenshot + 1));
gallery.classList.add("is-gallery");
showPlatform("ios");
document.querySelector(".screenshot-platforms").hidden = false;

async function showRelease() {
  const response = await fetch("apps.json");
  if (!response.ok) return;
  const catalog = await response.json();
  const app = catalog.apps.find(item => item.bundleIdentifier === "io.github.warpscout-x.app");
  const release = app?.versions[0];
  if (!release) return;

  const download = document.getElementById("download");
  download.href = release.downloadURL;
  download.textContent = "iOS IPA · ARM64";
  document.getElementById("release-details").textContent =
    `v${release.version} · iOS ${release.minOSVersion}+`;
  const downloads = await fetch("downloads.json");
  if (!downloads.ok) return;
  const manifest = await downloads.json();
  if (manifest.version !== release.version) return;
  for (const [platform, suffix] of Object.entries({
    android: "-android-arm64.apk",
    linux: "-linux-x64.tar.gz",
    windows: "-windows-x64.zip",
  })) {
    const url = release.downloadURL.replace(/\.ipa$/, suffix);
    if (manifest.assets?.[platform]?.url !== url) continue;
    const link = document.getElementById(`download-${platform}`);
    link.href = url;
    link.hidden = false;
  }
}

showRelease().catch(() => {
  // The download link continues to point to GitHub Releases.
});
