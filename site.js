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
