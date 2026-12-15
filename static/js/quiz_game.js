/**
 * Moteur client du Quiz Challenge — parcours d'examen avec confirmation inline
 * et correction filtrable. Connecté aux routes /games/quiz/start, /submit et /history.
 */
(() => {
  const root = document.getElementById("quiz-app");
  const UI = window.TriPlayUI;
  if (!root || !UI) return;

  const startUrl = root.dataset.startUrl;
  const submitUrl = root.dataset.submitUrl;
  const historyUrl = root.dataset.historyUrl;
  const isAuthenticated = root.dataset.authenticated === "true";

  const errorBox = document.getElementById("quiz-error");
  const playArea = document.getElementById("quiz-play-area");
  const resultSection = document.getElementById("quiz-result");

  const categorySelect = document.getElementById("quiz-category");
  const startBtn = document.getElementById("quiz-start-btn");
  const changeThemeBtn = document.getElementById("quiz-change-theme-btn");
  const resultThemeBtn = document.getElementById("quiz-result-theme-btn");
  const prevBtn = document.getElementById("quiz-prev-btn");
  const nextBtn = document.getElementById("quiz-next-btn");
  const submitBtn = document.getElementById("quiz-submit-btn");
  const replayBtn = document.getElementById("quiz-replay-btn");

  const confirmBox = document.getElementById("quiz-confirm-box");
  const confirmText = document.getElementById("quiz-confirm-text");
  const confirmYesBtn = document.getElementById("quiz-confirm-yes");
  const confirmCancelBtn = document.getElementById("quiz-confirm-cancel");

  const currentNumEl = document.getElementById("quiz-current-num");
  const totalNumEl = document.getElementById("quiz-total-num");
  const totalNumEl2 = document.getElementById("quiz-total-num-2");
  const answeredCountEl = document.getElementById("quiz-answered-count");
  const elapsedEl = document.getElementById("quiz-elapsed");
  const progressBar = document.getElementById("quiz-progress-bar");

  const navPillsEl = document.getElementById("quiz-nav-pills");
  const questionCatEl = document.getElementById("quiz-question-cat");
  const questionTextEl = document.getElementById("quiz-question-text");
  const optionsEl = document.getElementById("quiz-options");
  const statusEl = document.getElementById("quiz-status");
  const correctionsEl = document.getElementById("quiz-corrections");
  const filterAllBtn = document.getElementById("filter-all");
  const filterErrorsBtn = document.getElementById("filter-errors");
  const historyBody = document.getElementById("quiz-history-body");
  const historyCount = document.getElementById("quiz-history-count");

  let partieId = null;
  let questions = [];
  let answers = {}; // { question_id: option_index }
  let lastCorrections = [];
  let activeFilter = "all";
  let currentIndex = 0;
  let startedAtMs = 0;
  let elapsedInterval = null;
  let isSubmitting = false;

  function stopClock() {
    if (elapsedInterval !== null) {
      window.clearInterval(elapsedInterval);
      elapsedInterval = null;
    }
  }

  function formatDuration(sec) {
    const m = Math.floor(sec / 60);
    const s = sec % 60;
    return `${String(m).padStart(2, "0")}:${String(s).padStart(2, "0")}`;
  }

  function hideConfirm() {
    confirmBox.classList.add("hidden");
  }

  function updateActionPriority() {
    const allAnswered = questions.length > 0 && Object.keys(answers).length === questions.length;
    const isLast = currentIndex >= questions.length - 1;
    const emphasizeSubmit = allAnswered || isLast;

    submitBtn.classList.toggle("btn-primary", emphasizeSubmit);
    submitBtn.classList.toggle("btn-secondary", !emphasizeSubmit);
    nextBtn.classList.toggle("btn-primary", !emphasizeSubmit);
    nextBtn.classList.toggle("btn-secondary", emphasizeSubmit);
  }

  function updateProgress() {
    const total = questions.length;
    const answered = Object.keys(answers).length;
    currentNumEl.textContent = String(currentIndex + 1);
    totalNumEl.textContent = String(total);
    totalNumEl2.textContent = String(total);
    answeredCountEl.textContent = String(answered);
    UI.setProgress(progressBar, total ? answered / total : 0);
    updateActionPriority();
  }

  function renderRail() {
    navPillsEl.replaceChildren();
    questions.forEach((q, idx) => {
      const btn = document.createElement("button");
      btn.type = "button";
      btn.className = "quiz-step";
      if (answers[q.id] !== undefined) btn.classList.add("is-answered");
      if (idx === currentIndex) btn.classList.add("is-current");
      btn.textContent = String(idx + 1);
      btn.setAttribute("aria-label", `Question ${idx + 1}${answers[q.id] !== undefined ? " (répondue)" : ""}`);
      btn.addEventListener("click", () => {
        hideConfirm();
        currentIndex = idx;
        renderQuestion();
      });
      navPillsEl.appendChild(btn);
    });
  }

  function renderQuestion() {
    const q = questions[currentIndex];
    if (!q) return;

    updateProgress();
    renderRail();

    questionCatEl.textContent = q.categorie || "Quiz";
    questionTextEl.textContent = q.enonce;

    optionsEl.replaceChildren();
    q.propositions.forEach((prop, optIndex) => {
      const btn = document.createElement("button");
      btn.type = "button";
      btn.className = "quiz-option";
      btn.setAttribute("role", "radio");
      const isSelected = answers[q.id] === optIndex;
      btn.setAttribute("aria-checked", String(isSelected));
      if (isSelected) btn.classList.add("is-selected");

      const key = document.createElement("span");
      key.className = "option-key";
      key.textContent = String(optIndex + 1);

      const label = document.createElement("span");
      label.className = "option-text";
      label.textContent = prop;

      btn.append(key, label);
      btn.addEventListener("click", () => selectOption(q.id, optIndex));
      optionsEl.appendChild(btn);
    });

    prevBtn.disabled = currentIndex === 0;
    nextBtn.disabled = currentIndex >= questions.length - 1;
  }

  function selectOption(questionId, optIndex) {
    hideConfirm();
    answers[questionId] = optIndex;
    renderQuestion();
    const answered = Object.keys(answers).length;
    statusEl.textContent = answered === questions.length
      ? "Toutes les questions sont complétées."
      : `${answered} sur ${questions.length} répondue${answered > 1 ? "s" : ""}.`;
  }

  function resetToThemeSelection() {
    stopClock();
    hideConfirm();
    partieId = null;
    questions = [];
    answers = {};
    isSubmitting = false;
    UI.clearAlert(errorBox);
    playArea.classList.add("hidden");
    resultSection.classList.add("hidden");
    categorySelect.disabled = false;
    startBtn.disabled = !isAuthenticated;
    categorySelect.focus();
  }

  async function startQuiz(triggerBtn = startBtn) {
    UI.clearAlert(errorBox);
    hideConfirm();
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
        throw new Error(data.error || `Impossible de lancer le quiz (HTTP ${resp.status}).`);
      }

      partieId = data.partie_id;
      questions = data.questions || [];
      answers = {};
      currentIndex = 0;
      isSubmitting = false;
      UI.setButtonBusy(submitBtn, false);

      resultSection.classList.add("hidden");
      playArea.classList.remove("hidden");

      startedAtMs = performance.now();
      elapsedEl.textContent = "00:00";
      stopClock();
      elapsedInterval = window.setInterval(() => {
        const sec = Math.floor((performance.now() - startedAtMs) / 1000);
        elapsedEl.textContent = formatDuration(sec);
      }, 500);

      statusEl.textContent = "";
      renderQuestion();
      playArea.scrollIntoView({ behavior: "smooth", block: "start" });
    } catch (err) {
      UI.showAlert(errorBox, err.message || "Erreur réseau lors du démarrage du quiz.");
      categorySelect.disabled = false;
      startBtn.disabled = !isAuthenticated;
    } finally {
      UI.setButtonBusy(triggerBtn, false);
      if (!isAuthenticated || partieId) {
        startBtn.disabled = true;
      }
    }
  }

  function requestSubmit() {
    if (isSubmitting || !partieId) return;
    const unanswered = questions.length - Object.keys(answers).length;
    if (unanswered > 0) {
      confirmText.textContent = `Il reste ${unanswered} question${unanswered > 1 ? "s" : ""} sans réponse (0 pt). Voulez-vous valider la série maintenant ?`;
      confirmBox.classList.remove("hidden");
      confirmCancelBtn.focus();
      return;
    }
    executeSubmit();
  }

  async function executeSubmit() {
    if (isSubmitting || !partieId) return;
    hideConfirm();
    isSubmitting = true;
    UI.setButtonBusy(submitBtn, true, "Validation…");
    stopClock();
    UI.clearAlert(errorBox);
    statusEl.textContent = "Vérification des réponses…";

    try {
      const resp = await fetch(submitUrl, {
        method: "POST",
        headers: { "Content-Type": "application/json", Accept: "application/json" },
        body: JSON.stringify({
          partie_id: partieId,
          reponses: answers,
        }),
      });
      const data = await resp.json();
      if (!resp.ok) {
        throw new Error(data.error || `Erreur lors de la validation (HTTP ${resp.status}).`);
      }

      partieId = null;
      categorySelect.disabled = false;
      startBtn.disabled = !isAuthenticated;
      displayResult(data);
      refreshHistory();
    } catch (err) {
      UI.showAlert(errorBox, err.message || "Impossible de valider le quiz.");
      isSubmitting = false;
      UI.setButtonBusy(submitBtn, false);
      statusEl.textContent = "";
    }
  }

  function renderCorrections(filter) {
    activeFilter = filter;
    filterAllBtn.classList.toggle("is-active", filter === "all");
    filterAllBtn.setAttribute("aria-selected", String(filter === "all"));
    filterErrorsBtn.classList.toggle("is-active", filter === "errors");
    filterErrorsBtn.setAttribute("aria-selected", String(filter === "errors"));

    const visible = filter === "errors"
      ? lastCorrections.filter((item) => !item.est_correcte)
      : lastCorrections;

    correctionsEl.replaceChildren();
    if (!visible.length) {
      const empty = document.createElement("p");
      empty.className = "table-state";
      empty.textContent = "Sans faute — aucune erreur à revoir.";
      correctionsEl.appendChild(empty);
      return;
    }

    visible.forEach((item) => {
      const originalIndex = lastCorrections.indexOf(item) + 1;
      const row = document.createElement("article");
      row.className = "correction-row";

      const content = document.createElement("div");

      const title = document.createElement("p");
      title.className = "correction-question";
      title.textContent = `${originalIndex}. ${item.enonce}`;
      content.appendChild(title);

      const playerLine = document.createElement("p");
      playerLine.className = "correction-detail";
      playerLine.append("Votre réponse : ");
      const playerStrong = document.createElement("strong");
      playerStrong.textContent = item.sans_reponse ? "Aucune" : item.reponse_joueur;
      playerLine.appendChild(playerStrong);
      content.appendChild(playerLine);

      if (!item.est_correcte) {
        const goodLine = document.createElement("p");
        goodLine.className = "correction-detail";
        goodLine.append("Bonne réponse : ");
        const goodStrong = document.createElement("strong");
        goodStrong.textContent = item.bonne_reponse;
        goodLine.appendChild(goodStrong);
        content.appendChild(goodLine);
      }

      if (item.explication) {
        const explain = document.createElement("p");
        explain.className = "correction-explain";
        explain.textContent = item.explication;
        content.appendChild(explain);
      }

      const delta = document.createElement("span");
      delta.className = "delta-tag";
      if (item.points > 0) {
        delta.classList.add("delta-pos");
        delta.textContent = `+${item.points} pts`;
      } else if (item.points < 0) {
        delta.classList.add("delta-neg");
        delta.textContent = `${item.points} pts`;
      } else {
        delta.classList.add("delta-zero");
        delta.textContent = "0 pt";
      }

      row.append(content, delta);
      correctionsEl.appendChild(row);
    });
  }

  function displayResult(data) {
    document.getElementById("qres-points").textContent = String(data.points);
    document.getElementById("qres-max").textContent = String(data.score_max);
    document.getElementById("qres-good").textContent = String(data.bonnes_reponses);
    document.getElementById("qres-bad").textContent = String(data.mauvaises_reponses);
    document.getElementById("qres-skipped").textContent = String(data.sans_reponse);
    document.getElementById("qres-raw").textContent = `${data.score_brut} pts`;
    document.getElementById("qres-quiz-total").textContent = `${data.quiz_score} pts`;
    document.getElementById("qres-global-score").textContent = `${data.score_global} pts`;
    document.getElementById("qres-rank").textContent = data.rang
      ? `Rang actuel : #${data.rang} sur ${data.total_joueurs}`
      : "Non classé";

    let summary = `${data.bonnes_reponses} bonne${data.bonnes_reponses > 1 ? "s" : ""} réponse${data.bonnes_reponses > 1 ? "s" : ""} sur ${data.nb_questions}.`;
    if (data.score_plancher_applique) {
      summary += ` Score brut (${data.score_brut} pts) ramené au minimum de 0 pt.`;
    }
    document.getElementById("qres-summary").textContent = summary;

    lastCorrections = Array.isArray(data.corrections) ? data.corrections : [];
    const errorCount = lastCorrections.filter((item) => !item.est_correcte).length;
    filterAllBtn.textContent = `Toutes (${lastCorrections.length})`;
    filterErrorsBtn.textContent = `Erreurs uniquement (${errorCount})`;
    renderCorrections("all");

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
        { text: String(item.bonnes_reponses ?? 0), cls: "num" },
        { text: String(item.mauvaises_reponses ?? 0), cls: "num" },
        { text: `${item.score_brut ?? 0} pts`, cls: "num" },
        { text: `${item.score ?? 0} pts`, cls: "num" },
      ],
    });
  }

  // Raccourcis clavier sécurisés (1–4 choix, Haut/Bas options, Gauche/Droite questions)
  document.addEventListener("keydown", (event) => {
    if (playArea.classList.contains("hidden") || isSubmitting) return;
    if (event.ctrlKey || event.altKey || event.metaKey) return;
    const tag = event.target?.tagName;
    if (tag === "SELECT" || tag === "INPUT" || tag === "TEXTAREA") return;

    const q = questions[currentIndex];
    if (!q) return;

    if (event.key >= "1" && event.key <= "9") {
      const idx = Number(event.key) - 1;
      if (idx >= 0 && idx < q.propositions.length) {
        selectOption(q.id, idx);
      }
    } else if (event.key === "ArrowDown" || event.key === "ArrowUp") {
      if (!q.propositions.length) return;
      event.preventDefault();
      const currentChoice = answers[q.id];
      const delta = event.key === "ArrowDown" ? 1 : -1;
      const nextChoice = currentChoice === undefined
        ? (delta > 0 ? 0 : q.propositions.length - 1)
        : (currentChoice + delta + q.propositions.length) % q.propositions.length;
      selectOption(q.id, nextChoice);
    } else if (event.key === "ArrowRight" && currentIndex < questions.length - 1) {
      hideConfirm();
      currentIndex += 1;
      renderQuestion();
    } else if (event.key === "ArrowLeft" && currentIndex > 0) {
      hideConfirm();
      currentIndex -= 1;
      renderQuestion();
    }
  });

  startBtn.addEventListener("click", () => startQuiz(startBtn));
  replayBtn.addEventListener("click", () => startQuiz(replayBtn));
  changeThemeBtn.addEventListener("click", resetToThemeSelection);
  resultThemeBtn.addEventListener("click", resetToThemeSelection);
  prevBtn.addEventListener("click", () => {
    if (currentIndex > 0) {
      hideConfirm();
      currentIndex -= 1;
      renderQuestion();
    }
  });
  nextBtn.addEventListener("click", () => {
    if (currentIndex < questions.length - 1) {
      hideConfirm();
      currentIndex += 1;
      renderQuestion();
    }
  });
  submitBtn.addEventListener("click", requestSubmit);
  confirmYesBtn.addEventListener("click", executeSubmit);
  confirmCancelBtn.addEventListener("click", hideConfirm);

  filterAllBtn.addEventListener("click", () => renderCorrections("all"));
  filterErrorsBtn.addEventListener("click", () => renderCorrections("errors"));

  refreshHistory();
})();
