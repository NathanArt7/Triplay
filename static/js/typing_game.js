/**
 * Moteur client du Typing Challenge — surface de frappe unifiée.
 * Connecté aux routes POST /games/typing/start, POST /games/typing/submit et GET /games/typing/history.
 */
(() => {
  const root = document.getElementById("typing-app");
  const UI = window.TriPlayUI;
  if (!root || !UI) return;

  const startUrl = root.dataset.startUrl;
  const submitUrl = root.dataset.submitUrl;
  const historyUrl = root.dataset.historyUrl;
  const defaultDuration = Number(root.dataset.duration || 60);
  const isAuthenticated = root.dataset.authenticated === "true";

  const errorBox = document.getElementById("typing-error");
  const playArea = document.getElementById("typing-play-area");
  const resultSection = document.getElementById("typing-result");

  const categorySelect = document.getElementById("typing-category");
  const startBtn = document.getElementById("typing-start-btn");
  const restartBtn = document.getElementById("typing-restart-btn");
  const changeThemeBtn = document.getElementById("typing-change-theme-btn");
  const resultThemeBtn = document.getElementById("typing-result-theme-btn");
  const submitBtn = document.getElementById("typing-submit-btn");
  const replayBtn = document.getElementById("typing-replay-btn");

  const timerBox = document.getElementById("timer-box");
  const timerEl = document.getElementById("typing-timer");
  const wpmEl = document.getElementById("typing-wpm");
  const accuracyEl = document.getElementById("typing-accuracy");
  const progressEl = document.getElementById("typing-progress");
  const progressBar = document.getElementById("typing-progress-bar");

  const stageEl = document.getElementById("typing-stage");
  const focusHintEl = document.getElementById("typing-focus-hint");
  const textTitleEl = document.getElementById("typing-text-title");
  const textCatEl = document.getElementById("typing-text-category");
  const promptEl = document.getElementById("typing-prompt");
  const inputEl = document.getElementById("typing-input");
  const statusEl = document.getElementById("typing-status");
  const historyBody = document.getElementById("typing-history-body");
  const historyCount = document.getElementById("typing-history-count");

  let partieId = null;
  let referenceChars = [];
  let charSpans = [];
  let spanStates = [];
  let durationSec = defaultDuration;
  let startedAtMs = 0;
  let timerInterval = null;
  let typingPauseTimer = null;
  let isSubmitting = false;
  let gameFinished = false;

  function normalizeChar(ch) {
    if (ch === "\u2019" || ch === "\u2018") return "'";
    if (ch === "\u00a0") return " ";
    return ch;
  }

  function stopTimer() {
    if (timerInterval !== null) {
      window.clearInterval(timerInterval);
      timerInterval = null;
    }
  }

  function renderPrompt(text) {
    promptEl.replaceChildren();
    referenceChars = Array.from(text);
    spanStates = new Array(referenceChars.length).fill("");
    const fragment = document.createDocumentFragment();
    charSpans = referenceChars.map((ch, idx) => {
      const span = document.createElement("span");
      span.textContent = ch;
      if (idx === 0) {
        span.className = "char-current";
        spanStates[0] = "char-current";
      }
      fragment.appendChild(span);
      return span;
    });
    promptEl.appendChild(fragment);
  }

  function updateLiveFeedback() {
    const typed = Array.from(inputEl.value);
    let correct = 0;

    for (let i = 0; i < charSpans.length; i += 1) {
      let nextState = "";
      if (i < typed.length) {
        if (normalizeChar(typed[i]) === normalizeChar(referenceChars[i])) {
          nextState = "char-ok";
          correct += 1;
        } else {
          nextState = "char-err";
        }
      } else if (i === typed.length) {
        nextState = "char-current";
      }
      if (spanStates[i] !== nextState) {
        charSpans[i].className = nextState;
        spanStates[i] = nextState;
      }
    }

    const elapsedSec = Math.max(1, (performance.now() - startedAtMs) / 1000);
    const accuracy = typed.length ? Math.round((correct / typed.length) * 100) : 100;
    const wpm = Math.round((correct / 5) / (elapsedSec / 60));
    const ratio = referenceChars.length
      ? Math.min(1, Math.min(typed.length, referenceChars.length) / referenceChars.length)
      : 0;

    wpmEl.textContent = String(wpm);
    accuracyEl.textContent = String(accuracy);
    progressEl.textContent = String(Math.round(ratio * 100));
    UI.setProgress(progressBar, ratio);

    if (typed.length >= referenceChars.length && !gameFinished) {
      submitTyping("Texte complété — validation en cours…");
    }
  }

  function tickTimer() {
    const elapsed = Math.floor((performance.now() - startedAtMs) / 1000);
    const remaining = Math.max(0, durationSec - elapsed);
    timerEl.textContent = String(remaining);
    timerBox.classList.toggle("is-urgent", remaining <= 10);

    if (remaining <= 0 && !gameFinished) {
      submitTyping("Temps écoulé — validation en cours…");
    }
  }

  function resetToThemeSelection() {
    stopTimer();
    partieId = null;
    gameFinished = false;
    isSubmitting = false;
    UI.clearAlert(errorBox);
    playArea.classList.add("hidden");
    resultSection.classList.add("hidden");
    categorySelect.disabled = false;
    startBtn.disabled = !isAuthenticated;
    categorySelect.focus();
  }

  async function startGame(triggerBtn = startBtn) {
    UI.clearAlert(errorBox);
    UI.setButtonBusy(triggerBtn, true, "Chargement…");
    categorySelect.disabled = true;

    try {
      const resp = await fetch(startUrl, {
        method: "POST",
        headers: { "Content-Type": "application/json", Accept: "application/json" },
        body: JSON.stringify({ categorie: categorySelect.value }),
      });
      const data = await resp.json();
      if (!resp.ok) {
        throw new Error(data.error || `Impossible de démarrer la partie (HTTP ${resp.status}).`);
      }

      partieId = data.partie_id;
      durationSec = Number(data.duree || defaultDuration);
      gameFinished = false;
      isSubmitting = false;

      textTitleEl.textContent = data.titre || "Texte de référence";
      textCatEl.textContent = data.categorie || "Général";
      renderPrompt(data.texte);

      inputEl.value = "";
      inputEl.disabled = false;
      UI.setButtonBusy(submitBtn, false);

      timerEl.textContent = String(durationSec);
      timerBox.classList.remove("is-urgent");
      wpmEl.textContent = "0";
      accuracyEl.textContent = "100";
      progressEl.textContent = "0";
      UI.setProgress(progressBar, 0);
      statusEl.textContent = "Commencez à taper directement — le copier-coller est désactivé.";

      resultSection.classList.add("hidden");
      playArea.classList.remove("hidden");

      startedAtMs = performance.now();
      stopTimer();
      timerInterval = window.setInterval(tickTimer, 200);
      playArea.scrollIntoView({ behavior: "smooth", block: "start" });
      inputEl.focus({ preventScroll: true });
    } catch (err) {
      UI.showAlert(errorBox, err.message || "Erreur réseau lors du démarrage.");
      categorySelect.disabled = false;
      startBtn.disabled = !isAuthenticated;
    } finally {
      UI.setButtonBusy(triggerBtn, false);
      if (!isAuthenticated || (!gameFinished && partieId)) {
        startBtn.disabled = true;
      }
    }
  }

  async function submitTyping(statusMessage = "Validation en cours…") {
    if (isSubmitting || gameFinished || !partieId) return;
    isSubmitting = true;
    stopTimer();
    inputEl.disabled = true;
    UI.setButtonBusy(submitBtn, true, "Validation…");
    statusEl.textContent = statusMessage;
    UI.clearAlert(errorBox);

    const elapsedSec = Math.min(
      durationSec,
      Math.max(0.1, (performance.now() - startedAtMs) / 1000)
    );

    try {
      const resp = await fetch(submitUrl, {
        method: "POST",
        headers: { "Content-Type": "application/json", Accept: "application/json" },
        body: JSON.stringify({
          partie_id: partieId,
          texte_saisi: inputEl.value,
          duree: Number(elapsedSec.toFixed(2)),
        }),
      });
      const data = await resp.json();
      if (!resp.ok) {
        throw new Error(data.error || `Erreur lors de la validation (HTTP ${resp.status}).`);
      }

      gameFinished = true;
      categorySelect.disabled = false;
      startBtn.disabled = !isAuthenticated;
      displayResult(data);
      refreshHistory();
    } catch (err) {
      UI.showAlert(errorBox, err.message || "Impossible de valider la partie.");
      isSubmitting = false;
      inputEl.disabled = false;
      UI.setButtonBusy(submitBtn, false);
      statusEl.textContent = "Validation non enregistrée. Corrigez ou lancez un nouveau texte.";
    }
  }

  function displayResult(data) {
    document.getElementById("res-points").textContent = String(data.points);
    document.getElementById("res-vitesse").textContent = `${data.vitesse} MPM`;
    document.getElementById("res-precision").textContent = `${data.precision} %`;
    document.getElementById("res-correct").textContent = `${data.caracteres_corrects} / ${data.caracteres_reference}`;
    document.getElementById("res-errors").textContent = String(data.erreurs);
    document.getElementById("res-typing-total").textContent = `${data.typing_score} pts`;
    document.getElementById("res-global-score").textContent = `${data.score_global} pts`;
    document.getElementById("res-rank").textContent = data.rang
      ? `Rang actuel : #${data.rang} sur ${data.total_joueurs}`
      : "Non classé";

    document.getElementById("res-summary").textContent = data.texte_complet
      ? `Texte entièrement saisi en ${data.duree_effective} s.`
      : `${data.progression} % du texte parcouru sur la durée impartie.`;

    playArea.classList.add("hidden");
    resultSection.classList.remove("hidden");
    replayBtn.focus();
  }

  function refreshHistory() {
    if (!isAuthenticated || !historyBody) return;
    UI.loadHistory({
      url: historyUrl,
      tbody: historyBody,
      countEl: historyCount,
      colCount: 5,
      emptyText: "Aucune partie enregistrée pour l'instant.",
      mapRow: (item) => [
        { text: UI.formatDate(item.date_fin), cls: "tabular" },
        { text: item.categorie || "Général", cls: "" },
        { text: `${item.vitesse ?? 0} MPM`, cls: "num" },
        { text: `${item.precision ?? 0} %`, cls: "num" },
        { text: `${item.score ?? 0} pts`, cls: "num" },
      ],
    });
  }

  // Focus unifié sur la surface de frappe
  stageEl.addEventListener("click", (event) => {
    if (event.target.closest("button")) return;
    if (!gameFinished && !isSubmitting) {
      inputEl.focus();
    }
  });

  inputEl.addEventListener("focus", () => {
    stageEl.classList.add("is-focused");
    focusHintEl.classList.add("hidden");
  });

  inputEl.addEventListener("blur", () => {
    stageEl.classList.remove("is-focused", "is-typing");
    if (!gameFinished && !isSubmitting && !playArea.classList.contains("hidden")) {
      focusHintEl.classList.remove("hidden");
    }
  });

  inputEl.addEventListener("paste", (event) => {
    event.preventDefault();
    statusEl.textContent = "Le copier-coller est désactivé pour le Typing Challenge.";
  });

  inputEl.addEventListener("input", () => {
    if (gameFinished || isSubmitting) return;
    stageEl.classList.add("is-typing");
    window.clearTimeout(typingPauseTimer);
    typingPauseTimer = window.setTimeout(() => stageEl.classList.remove("is-typing"), 450);
    updateLiveFeedback();
  });

  startBtn.addEventListener("click", () => startGame(startBtn));
  restartBtn.addEventListener("click", () => startGame(restartBtn));
  replayBtn.addEventListener("click", () => startGame(replayBtn));
  changeThemeBtn.addEventListener("click", resetToThemeSelection);
  resultThemeBtn.addEventListener("click", resetToThemeSelection);
  submitBtn.addEventListener("click", () => submitTyping());

  refreshHistory();
})();
