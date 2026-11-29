const REFRESH_MS = 5000;
const leaderboard = document.querySelector('[data-leaderboard]');
const status = document.getElementById('status');
const podium = document.getElementById('podium');
const rows = document.getElementById('rows');

function renderPlayers(players, me) {
  podium.replaceChildren();

  for (const player of players.slice(0, 3)) {
    const card = document.createElement('div');
    card.className = `card${player.rank === 1 ? ' p1' : ''}`;

    const rank = document.createElement('div');
    rank.className = 'rank';
    rank.textContent = `#${player.rank}`;

    const name = document.createElement('strong');
    name.textContent = player.name;

    const score = document.createElement('div');
    score.className = 'small';
    score.textContent = `${player.score} pts`;

    card.append(rank, name, score);
    podium.append(card);
  }

  if (!players.length) {
    const empty = document.createElement('p');
    empty.className = 'small';
    empty.textContent = 'Aucun joueur classé pour le moment.';
    podium.append(empty);
  }

  if (rows) {
    rows.replaceChildren();
    for (const player of players) {
      const row = document.createElement('tr');
      if (player.name === me) row.className = 'me';

      for (const value of [player.rank, player.name, player.score]) {
        const cell = document.createElement('td');
        cell.textContent = String(value);
        row.append(cell);
      }

      row.lastElementChild.className = 'num';
      rows.append(row);
    }

    if (!players.length) {
      const row = document.createElement('tr');
      const cell = document.createElement('td');
      cell.colSpan = 3;
      cell.textContent = 'Jouez une partie pour apparaître dans le classement.';
      row.append(cell);
      rows.append(row);
    }
  }
}

function parseResponse(data) {
  if (!data || !Array.isArray(data.players) || typeof data.me !== 'string') {
    throw new Error('Format de classement invalide');
  }

  const players = data.players.map(player => {
    if (!player || !Number.isInteger(player.rank) || player.rank < 1 ||
        typeof player.name !== 'string' || !Number.isFinite(player.score)) {
      throw new Error('Entrée de classement invalide');
    }
    return player;
  });

  return { players, me: data.me };
}

async function refresh() {
  if (!leaderboard || !status || !podium) return;

  const endpoint = leaderboard.dataset.endpoint;
  const limit = Number.parseInt(leaderboard.dataset.limit || '20', 10);
  let timeout;

  try {
    if (!endpoint || !Number.isInteger(limit) || limit < 1) {
      throw new Error('Configuration du classement invalide');
    }

    const controller = new AbortController();
    timeout = window.setTimeout(() => controller.abort(), 8000);
    const url = new URL(endpoint, window.location.href);
    url.searchParams.set('limit', String(limit));

    const response = await fetch(url, {
      headers: { Accept: 'application/json' },
      cache: 'no-store',
      signal: controller.signal,
    });
    if (!response.ok) throw new Error(`Erreur HTTP ${response.status}`);

    const { players, me } = parseResponse(await response.json());
    renderPlayers(players, me);
    status.closest('.live').classList.remove('is-error');
    status.textContent = `Mis à jour à ${new Date().toLocaleTimeString('fr-FR')}`;
  } catch (error) {
    console.error('Impossible de charger le classement.', error);
    status.closest('.live').classList.add('is-error');
    status.textContent = 'Classement indisponible. Nouvelle tentative automatique…';
  } finally {
    window.clearTimeout(timeout);
    window.setTimeout(refresh, REFRESH_MS);
  }
}

refresh();
