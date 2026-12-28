/* Habit-floor doors on the house shell. No second player. */

document.getElementById("dailyBtn")?.addEventListener("click", () => {
  document.getElementById("freq-badge")?.click();
});

document.getElementById("tuneBtn")?.addEventListener("click", () => {
  if (typeof lchGoto === "function") lchGoto("/tune");
});

/* Playlists and Go Deeper are links on the home. The house click handler routes them.
   Sessions are painted and started by sessions.js. */
