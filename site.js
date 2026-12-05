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
const galleryStatus = document.getElementById("screenshot-status");
let screenshot = 0;

function showScreenshot(index) {
  screenshot = (index + frames.length) % frames.length;
  for (const [position, frame] of frames.entries()) {
    frame.hidden = position !== screenshot;
  }
  const caption = frames[screenshot].querySelector("figcaption").textContent;
  galleryStatus.textContent = `${screenshot + 1} of ${frames.length} · ${caption}`;
}

document.getElementById("screenshot-previous").addEventListener("click", () => showScreenshot(screenshot - 1));
document.getElementById("screenshot-next").addEventListener("click", () => showScreenshot(screenshot + 1));
gallery.classList.add("is-gallery");
showScreenshot(0);
document.querySelector(".gallery-controls").hidden = false;

async function showRelease() {
  const response = await fetch("apps.json");
  if (!response.ok) return;
  const catalog = await response.json();
  const app = catalog.apps.find(item => item.bundleIdentifier === "io.github.warpscout-x.app");
  const release = app?.versions[0];
  if (!release) return;

  const download = document.getElementById("download");
  download.href = release.downloadURL;
  download.textContent = "Download IPA";
  const size = new Intl.NumberFormat("en", { maximumFractionDigits: 1 }).format(release.size / 1e6);
  document.getElementById("release-details").textContent =
    `v${release.version} · iOS ${release.minOSVersion}+ · ${size} MB`;
}

showRelease().catch(() => {
  // The download link continues to point to GitHub Releases.
});
