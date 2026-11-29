const gameRoot = document.querySelector('[data-game]');
const arena = document.getElementById('arena');
const timerDisplay = document.getElementById('timer');
const scoreDisplay = document.getElementById('live-score');
const gameStatus = document.getElementById('game-status');
const startButton = document.getElementById('start');

const TYPING_TEXT = 'Chaque partie est une nouvelle occasion de progresser. Concentrez-vous sur le texte, gardez un rythme régulier et privilégiez la précision. Avec un peu de pratique, vous irez plus vite tout en faisant moins d’erreurs. Le meilleur score récompense les caractères correctement saisis et votre précision.';

const QUESTIONS = [
  { question: 'Quelle est la capitale du Togo ?', options: ['Lomé', 'Kara', 'Atakpamé', 'Sokodé'], answer: 0 },
  { question: 'Combien font 7 × 8 ?', options: ['54', '56', '64', '48'], answer: 1 },
  { question: 'Quelle planète est surnommée la planète rouge ?', options: ['Vénus', 'Jupiter', 'Mars', 'Mercure'], answer: 2 },
  { question: 'Quel est le plus grand océan du monde ?', options: ['Atlantique', 'Indien', 'Arctique', 'Pacifique'], answer: 3 },
  { question: 'Combien de côtés possède un hexagone ?', options: ['5', '6', '7', '8'], answer: 1 },
  { question: 'Quel gaz les plantes absorbent-elles principalement ?', options: ['Oxygène', 'Azote', 'Dioxyde de carbone', 'Hélium'], answer: 2 },
  { question: 'Quel est le résultat de 100 ÷ 4 ?', options: ['20', '25', '40', '24'], answer: 1 },
  { question: 'Sur quel continent se trouve le Togo ?', options: ['Afrique', 'Asie', 'Europe', 'Amérique'], answer: 0 },
  { question: 'Combien de minutes y a-t-il dans deux heures ?', options: ['100', '110', '120', '90'], answer: 2 },
  { question: 'Quel instrument mesure la température ?', options: ['Baromètre', 'Thermomètre', 'Chronomètre', 'Boussole'], answer: 1 },
];

let intervalId;
let score = 0;
let correctAnswers = 0;
let questionIndex = 0;
let questions = [];
let startedAt = 0;
let gameEnded = false;

function makeElement(tag, className, text) {
  const element = document.createElement(tag);
  if (className) element.className = className;
  if (text !== undefined) element.textContent = text;
  return element;
}

function updateScore(value) {
  score = value;
  scoreDisplay.textContent = String(score);
}

function clearTimer() {
  if (intervalId !== undefined) {
    window.clearInterval(intervalId);
    intervalId = undefined;
  }
}

function updateTimer() {
  const duration = Number(gameRoot.dataset.duration);
  const remaining = Math.max(0, duration - Math.floor((performance.now() - startedAt) / 1000));
  timerDisplay.textContent = String(remaining);
  if (remaining === 0) finishGame();
}

function startClock() {
  startedAt = performance.now();
  const duration = Number(gameRoot.dataset.duration);
  timerDisplay.textContent = String(duration);
  intervalId = window.setInterval(updateTimer, 100);
}

function finishGame(details = '') {
  if (gameEnded) return;
  gameEnded = true;
  clearTimer();
  const duration = Number(gameRoot.dataset.duration);
  if (duration > 0) {
    timerDisplay.textContent = String(Math.max(0, duration - Math.floor((performance.now() - startedAt) / 1000)));
  }

  const result = makeElement('section', 'game-result');
  result.setAttribute('aria-labelledby', 'game-result-title');
  result.append(makeElement('h2', '', 'Partie terminée'));
  result.lastElementChild.id = 'game-result-title';
  result.append(makeElement('p', 'score', `${score} points`));
  if (details) result.append(makeElement('p', 'small', details));
  result.append(makeElement('p', 'small', 'Résultat d’entraînement uniquement : il n’est pas enregistré au classement.'));

  const replay = makeElement('button', 'btn', 'Rejouer');
  replay.type = 'button';
  replay.addEventListener('click', startGame);
  result.append(replay);
  arena.replaceChildren(result);
  gameStatus.textContent = 'Partie terminée.';
  replay.focus();
}

function startClickGame() {
  const board = makeElement('div', 'game-board');
  board.setAttribute('aria-label', 'Zone du Click Challenge');
  const target = makeElement('button', 'target-button', 'Cible +1');
  target.type = 'button';
  target.setAttribute('aria-label', 'Cliquer sur la cible pour gagner un point');
  board.append(target);

  const moveTarget = () => {
    target.style.left = `${14 + Math.random() * 72}%`;
    target.style.top = `${18 + Math.random() * 64}%`;
  };
  moveTarget();
  target.addEventListener('click', () => {
    if (gameEnded) return;
    updateScore(Math.min(100, score + 1));
    if (score === 100) {
      finishGame('Limite de 100 points atteinte.');
      return;
    }
    moveTarget();
  });

  arena.replaceChildren(board);
  gameStatus.textContent = 'Cliquez sur la cible : 1 clic vaut 1 point, jusqu’à 100 points.';
  startClock();
}

function startTypingGame() {
  const wrapper = makeElement('div', 'game-board');
  const prompt = makeElement('p', 'typing-prompt', TYPING_TEXT);
  const label = makeElement('label', '', 'Recopiez le texte ici');
  const input = document.createElement('textarea');
  input.className = 'typing-input';
  input.id = 'typing-input';
  input.autocomplete = 'off';
  input.autocapitalize = 'off';
  input.spellcheck = false;
  label.htmlFor = input.id;
  label.append(input);

  const metrics = makeElement('div', 'typing-metrics');
  const correctCount = makeElement('span', 'small', 'Caractères corrects : 0');
  const accuracy = makeElement('span', 'small', 'Précision : 0 %');
  metrics.append(correctCount, accuracy);
  wrapper.append(prompt, label, metrics);
  arena.replaceChildren(wrapper);
  gameStatus.textContent = 'Saisissez le texte avant la fin du chronomètre.';

  const targetChars = Array.from(TYPING_TEXT);
  input.addEventListener('input', () => {
    if (gameEnded) return;
    const typedChars = Array.from(input.value);
    let correct = 0;
    for (let index = 0; index < typedChars.length; index += 1) {
      if (typedChars[index] === targetChars[index]) correct += 1;
    }
    const precision = typedChars.length ? correct / typedChars.length : 0;
    updateScore(Math.round(correct * precision));
    correctCount.textContent = `Caractères corrects : ${correct}`;
    accuracy.textContent = `Précision : ${Math.round(precision * 100)} %`;
    if (typedChars.length >= targetChars.length) {
      finishGame(`${correct} caractères corrects · précision ${Math.round(precision * 100)} %.`);
    }
  });

  startClock();
  input.focus();
}

function shuffle(items) {
  const shuffled = [...items];
  for (let index = shuffled.length - 1; index > 0; index -= 1) {
    const other = Math.floor(Math.random() * (index + 1));
    [shuffled[index], shuffled[other]] = [shuffled[other], shuffled[index]];
  }
  return shuffled;
}

function showQuestion() {
  if (questionIndex >= questions.length) {
    finishGame(`${correctAnswers} bonne(s) réponse(s) sur ${questions.length}.`);
    return;
  }

  const current = questions[questionIndex];
  const panel = makeElement('section', 'game-board quiz-question');
  const count = makeElement('p', 'small', `Question ${questionIndex + 1} sur ${questions.length}`);
  const prompt = makeElement('h2', '', current.question);
  const options = makeElement('div', 'quiz-options');

  current.options.forEach((option, index) => {
    const button = makeElement('button', 'btn', option);
    button.type = 'button';
    button.addEventListener('click', () => {
      if (gameEnded) return;
      let feedback;
      if (index === current.answer) {
        correctAnswers += 1;
        updateScore(score + 10);
        feedback = 'Bonne réponse ! +10 points.';
      } else {
        updateScore(score - 5);
        feedback = 'Réponse incorrecte. −5 points.';
      }
      questionIndex += 1;
      gameStatus.textContent = questionIndex < questions.length
        ? `${feedback} Question ${questionIndex + 1} sur ${questions.length}.`
        : feedback;
      showQuestion();
    });
    options.append(button);
  });

  panel.append(count, prompt, options);
  arena.replaceChildren(panel);
}

function startQuizGame() {
  questions = shuffle(QUESTIONS);
  questionIndex = 0;
  correctAnswers = 0;
  gameStatus.textContent = 'Répondez aux 10 questions. Bonne chance !';
  showQuestion();
}

function startGame() {
  clearTimer();
  gameEnded = false;
  updateScore(0);
  const game = gameRoot.dataset.game;

  if (game === 'click') startClickGame();
  else if (game === 'typing') startTypingGame();
  else if (game === 'quiz') startQuizGame();
  else {
    gameStatus.textContent = 'Ce jeu n’est pas disponible.';
    return;
  }
}

if (gameRoot && arena && timerDisplay && scoreDisplay && gameStatus && startButton) {
  startButton.addEventListener('click', startGame);
}
