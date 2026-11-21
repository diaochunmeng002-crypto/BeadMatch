/* BeadMatch static runtime: serve immutable content from exported JSON and
 * keep user history, stars, and difficulty settings in this browser. */
(function () {
  'use strict';

  const CFG = window.BEADMATCH_STATIC || { basePath: '', dataRoot: '/data' };
  const BASE = String(CFG.basePath || '').replace(/\/+$/, '');
  const DATA_ROOT = String(CFG.dataRoot || (BASE + '/data')).replace(/\/+$/, '');
  const nativeFetch = window.fetch.bind(window);
  const HISTORY_KEY = 'beadmatch.static.history.v1';
  const STARS_KEY = 'beadmatch.static.stars.v1';
  const HIDDEN_KEY = 'beadmatch.static.hidden.v1';

  const cache = new Map();

  function jsonResponse(data, status) {
    return new Response(JSON.stringify(data), {
      status: status || 200,
      headers: { 'Content-Type': 'application/json; charset=utf-8' },
    });
  }

  function errorResponse(detail, status) {
    return jsonResponse({ detail: detail }, status || 400);
  }

  function readStore(key, fallback) {
    try {
      const raw = localStorage.getItem(key);
      return raw ? JSON.parse(raw) : fallback;
    } catch (error) {
      return fallback;
    }
  }

  function writeStore(key, value) {
    try {
      localStorage.setItem(key, JSON.stringify(value));
    } catch (error) {
      /* Private mode or quota failure still leaves the current page usable. */
    }
  }

  async function loadJson(url) {
    if (!cache.has(url)) {
      cache.set(url, nativeFetch(url).then(async (response) => {
        if (!response.ok) throw new Error('HTTP ' + response.status + ': ' + url);
        return response.json();
      }));
    }
    return cache.get(url);
  }

  function dataUrl(relative) {
    return DATA_ROOT + '/' + String(relative).replace(/^\/+/, '');
  }

  async function loadSite() {
    return loadJson(dataUrl('site.json'));
  }

  async function loadLevels(gameId) {
    return loadJson(dataUrl('games/' + encodeURIComponent(gameId) + '/levels.json'));
  }

  async function loadIndex(gameId) {
    return loadJson(dataUrl('games/' + encodeURIComponent(gameId) + '/index.json'));
  }

  async function loadPuzzle(gameId, puzzleId) {
    return loadJson(
      dataUrl('games/' + encodeURIComponent(gameId)
        + '/puzzles/' + encodeURIComponent(puzzleId) + '.json')
    );
  }

  async function loadExtras() {
    return loadJson(dataUrl('extras.json'));
  }

  function localDay(ms) {
    const date = new Date(ms);
    const y = date.getFullYear();
    const m = String(date.getMonth() + 1).padStart(2, '0');
    const d = String(date.getDate()).padStart(2, '0');
    return y + '-' + m + '-' + d;
  }

  function recordServed(game, payload, source) {
    const rows = readStore(HISTORY_KEY, []);
    const now = Date.now();
    const nextId = rows.reduce((value, row) => Math.max(value, Number(row.id) || 0), 0) + 1;
    const detail = {};
    if (payload && payload.created_by) detail.created_by = payload.created_by;
    if (payload && payload.generator) detail.generator = payload.generator;
    rows.unshift({
      id: nextId,
      ts: new Date(now).toISOString(),
      day: localDay(now),
      game: game,
      puzzle_id: String((payload && payload.id) || ''),
      level: payload && payload.level !== undefined ? Number(payload.level) : null,
      event: 'served',
      source: source || 'static',
      player: null,
      detail: detail,
    });
    writeStore(HISTORY_KEY, rows.slice(0, 5000));
  }

  function queryHistory(params) {
    const limit = Math.max(1, Math.min(1000, Number(params.get('limit') || 200)));
    const offset = Math.max(0, Number(params.get('offset') || 0));
    const rows = readStore(HISTORY_KEY, []);
    return jsonResponse({
      count: Math.min(limit, Math.max(0, rows.length - offset)),
      offset: offset,
      events: rows.slice(offset, offset + limit),
    });
  }

  function listStars(params) {
    const game = params.get('game');
    const level = params.get('level');
    let rows = readStore(STARS_KEY, []);
    if (game) rows = rows.filter((row) => row.game === game);
    if (level !== null) rows = rows.filter((row) => Number(row.level) === Number(level));
    rows = rows.slice().sort((a, b) => b.created_at_ms - a.created_at_ms);
    return jsonResponse({ count: rows.length, stars: rows });
  }

  async function toggleStar(request) {
    let body;
    try {
      body = await request.json();
    } catch (error) {
      return errorResponse('收藏请求不是 JSON', 400);
    }
    const game = String(body.game || '').trim();
    const puzzleId = String(body.puzzle_id || '').trim();
    if (!game || !puzzleId) return errorResponse('游戏或题目为空', 400);

    let rows = readStore(STARS_KEY, []);
    const index = rows.findIndex((row) => row.game === game && row.puzzle_id === puzzleId);
    const starred = body.starred !== false;
    if (starred && index < 0) {
      rows.unshift({
        game: game,
        puzzle_id: puzzleId,
        level: body.level === undefined || body.level === null ? null : Number(body.level),
        created_at_ms: Date.now(),
      });
    } else if (!starred && index >= 0) {
      rows.splice(index, 1);
    }
    writeStore(STARS_KEY, rows);
    const current = rows.find((row) => row.game === game && row.puzzle_id === puzzleId);
    return jsonResponse({
      ok: true,
      game: game,
      puzzle_id: puzzleId,
      level: current ? current.level : (body.level == null ? null : Number(body.level)),
      starred: Boolean(current),
    });
  }

  function hiddenLevels() {
    const raw = readStore(HIDDEN_KEY, {});
    return raw && typeof raw === 'object' && !Array.isArray(raw) ? raw : {};
  }

  function filterLevels(payload) {
    const hidden = hiddenLevels();
    const pageLevel = Number(new URLSearchParams(location.search).get('level'));
    const gameId = payload.__game_id;
    const rows = Array.isArray(payload.levels) ? payload.levels.slice() : [];
    const blocked = new Set((hidden[gameId] || []).map(Number));
    let visible = rows.filter((row) => !blocked.has(Number(row.level))
      || Number(row.level) === pageLevel);
    if (!visible.length) visible = rows;
    const requested = visible.findIndex((row) => Number(row.level) === pageLevel);
    if (requested >= 0) visible.unshift(visible.splice(requested, 1)[0]);
    return Object.assign({}, payload, { levels: visible });
  }

  function difficultyPayload(site) {
    const hidden = hiddenLevels();
    const games = (site.games || []).map((game) => ({
      id: game.id,
      name: game.name,
      url: BASE + game.url,
      levels: (game.levels || []).map((row) => ({
        level: Number(row.level),
        count: Number(row.count || 0),
        name: String(row.name || ''),
        enabled: !(hidden[game.id] || []).map(Number).includes(Number(row.level)),
        url: BASE + '/games/' + encodeURIComponent(game.id)
          + '/?level=' + encodeURIComponent(row.level),
      })),
    }));
    return { count: games.length, games: games };
  }

  async function saveDifficulty(request) {
    const site = await loadSite();
    let body;
    try {
      body = await request.json();
    } catch (error) {
      return errorResponse('难度配置不是 JSON', 400);
    }
    const requested = body && body.hidden;
    if (!requested || typeof requested !== 'object' || Array.isArray(requested)) {
      return errorResponse('hidden 必须是对象', 400);
    }
    const byId = new Map((site.games || []).map((game) => [game.id, game]));
    const normalized = {};
    for (const [gameId, values] of Object.entries(requested)) {
      const game = byId.get(gameId);
      if (!game) return errorResponse('没有这个游戏：' + gameId, 400);
      const valid = new Set((game.levels || []).map((row) => Number(row.level)));
      const chosen = new Set((Array.isArray(values) ? values : []).map(Number));
      for (const value of chosen) {
        if (!valid.has(value)) return errorResponse(gameId + ' 没有这个难度：' + value, 400);
      }
      if (valid.size && Array.from(valid).every((value) => chosen.has(value))) {
        return errorResponse(gameId + ' 至少要保留一个难度', 400);
      }
      if (chosen.size) normalized[gameId] = Array.from(chosen).sort((a, b) => a - b);
    }
    writeStore(HIDDEN_KEY, normalized);
    return jsonResponse(difficultyPayload(site));
  }

  function normalizeOrder(value) {
    if (Array.isArray(value)) return value.map(String);
    const text = String(value || '').trim();
    if (!text) return [];
    const parts = text.split(/[\s,，、>→\-]+/).filter(Boolean);
    return parts.length === 1 && parts[0].length > 1 ? Array.from(parts[0]) : parts;
  }

  function positions(letter, order) {
    return order.reduce((out, value, index) => {
      if (value === letter) out.push(index);
      return out;
    }, []);
  }

  function holds(notation, order) {
    let match = notation.match(/^([A-Z])\.\.([A-Z])\.\.([A-Z])$/);
    if (match) {
      const left = positions(match[1], order);
      const middle = positions(match[2], order);
      const right = positions(match[3], order);
      return middle.some((i) => left.some((j) => right.some((k) =>
        i !== j && i !== k && Math.min(j, k) < i && i < Math.max(j, k))));
    }
    match = notation.match(/^([A-Z])~([1-9][0-9]*)~([A-Z])$/);
    if (match) {
      return positions(match[1], order).some((i) =>
        positions(match[3], order).some((j) => Math.abs(i - j) === Number(match[2]) + 1));
    }
    match = notation.match(/^([A-Z])@([<>])([1-9][0-9]*)$/);
    if (match) {
      const mine = positions(match[1], order);
      const count = Number(match[3]);
      return match[2] === '<'
        ? mine.some((i) => i < count)
        : mine.some((i) => i >= order.length - count);
    }
    match = notation.match(/^([A-Z])(!~|~~|@|>|<|~)([A-Z]|[0-9]+)$/);
    if (!match) return false;
    const mine = positions(match[1], order);
    const op = match[2];
    const rest = match[3];
    if (op === '!@') return mine.every((i) => i !== Number(rest) - 1);
    if (op === '!~') {
      const theirs = positions(rest, order);
      return !mine.some((i) => theirs.some((j) => i !== j && Math.abs(i - j) === 1));
    }
    for (const i of mine) {
      if (op === '@' && i === Number(rest) - 1) return true;
      if (!/[A-Z]/.test(rest)) continue;
      for (const j of positions(rest, order)) {
        if (i === j) continue;
        if (op === '~~' && Math.abs(i - j) === 1) return true;
        if (op === '>' && i > j) return true;
        if (op === '<' && i < j) return true;
        if (op === '~' && Math.abs(i - j) === 1) return true;
      }
    }
    return false;
  }

  async function checkLogic(request) {
    let body;
    try {
      body = await request.json();
    } catch (error) {
      return errorResponse('检查请求不是 JSON', 400);
    }
    const puzzle = await loadPuzzle('logic', String(body.id || ''));
    const order = normalizeOrder(body.order);
    const expected = (puzzle.participants || []).map(String);
    if (order.slice().sort().join('\0') !== expected.slice().sort().join('\0')) {
      return errorResponse('这个顺序不是这道题的参与者', 400);
    }
    const clues = puzzle.clues || [];
    const broken = clues.filter((clue) =>
      (clue.notations || []).some((notation) => !holds(notation, order)));
    return jsonResponse({
      ok: broken.length === 0,
      broken: broken,
      total_clues: clues.length,
      order: order,
    });
  }

  async function gameApi(gameId, action, params, request) {
    if (action === 'levels') {
      const payload = await loadLevels(gameId);
      payload.__game_id = gameId;
      const clean = filterLevels(payload);
      delete clean.__game_id;
      return jsonResponse(clean);
    }
    if (action === 'puzzles' && !params.has('__puzzle_id')) {
      const payload = await loadIndex(gameId);
      const level = params.get('level');
      const rows = level === null
        ? payload.puzzles
        : (payload.puzzles || []).filter((row) => Number(row.level) === Number(level));
      return jsonResponse({ count: rows.length, puzzles: rows });
    }
    if (action === 'health') {
      return jsonResponse({ ok: true, game: gameId, static: true });
    }
    if (action === 'check' && gameId === 'logic') {
      return checkLogic(request);
    }

    const puzzleId = params.get('__puzzle_id');
    if (puzzleId !== null) {
      const payload = await loadPuzzle(gameId, puzzleId);
      recordServed(gameId, payload, 'by_id');
      return jsonResponse(payload);
    }

    if (action === 'random' || action === 'next') {
      const indexPayload = await loadIndex(gameId);
      const level = Number(params.get('level') || 0);
      let pool = (indexPayload.puzzles || [])
        .filter((row) => Number(row.level) === level);
      if (!pool.length) return errorResponse('题库里没有 ' + level + ' 级的题', 404);
      let picked;
      if (action === 'next') {
        const after = params.get('after');
        const current = pool.findIndex((row) => String(row.id) === String(after));
        picked = pool[(current + 1) % pool.length];
      } else {
        const exclude = params.get('exclude');
        const available = pool.filter((row) => String(row.id) !== String(exclude));
        if (available.length) pool = available;
        picked = pool[Math.floor(Math.random() * pool.length)];
      }
      const payload = await loadPuzzle(gameId, String(picked.id));
      payload.pool_size = pool.length;
      recordServed(gameId, payload, action);
      return jsonResponse(payload);
    }
    return errorResponse('静态版本不支持这个接口：' + action, 404);
  }

  async function apiResponse(request, apiPath, url) {
    const params = url.searchParams;
    if (apiPath === '/api/health') {
      const site = await loadSite();
      return jsonResponse({ ok: true, static: true, games: (site.games || []).length });
    }
    if (apiPath === '/api/games') return jsonResponse(await loadSite());
    if (apiPath === '/api/history') return queryHistory(params);
    if (apiPath === '/api/history/clear' && request.method === 'POST') {
      const count = readStore(HISTORY_KEY, []).length;
      writeStore(HISTORY_KEY, []);
      return jsonResponse({ ok: true, deleted: count });
    }
    if (apiPath === '/api/stars') return listStars(params);
    if (apiPath === '/api/star' && request.method === 'POST') return toggleStar(request);
    if (apiPath === '/api/difficulty-settings') {
      if (request.method === 'PUT') return saveDifficulty(request);
      return jsonResponse(difficultyPayload(await loadSite()));
    }

    let match = apiPath.match(/^\/api\/extras\/([^/]+)\/view$/);
    if (match && request.method === 'POST') {
      const extraId = decodeURIComponent(match[1]);
      const extras = await loadExtras();
      const extra = extras.find((row) => row.id === extraId);
      if (!extra) return errorResponse('没有这个其他玩法', 404);
      let body;
      try { body = await request.json(); } catch (error) { body = {}; }
      const level = Number(body.level);
      const row = (extra.levels || [])[level - 1];
      if (!row) return errorResponse('没有这个难度：' + level, 400);
      recordServed(extraId, {
        id: row.name,
        level: level,
        created_by: '其他玩法',
      }, 'extra');
      return jsonResponse({
        ok: true,
        game: extraId,
        puzzle_id: row.name,
        level: level,
      });
    }

    match = apiPath.match(/^\/api\/games\/([^/]+)\/([^/]+)(?:\/([^/]+))?$/);
    if (match) {
      const gameId = decodeURIComponent(match[1]);
      const action = decodeURIComponent(match[2]);
      if (match[3]) {
        params.set('__puzzle_id', decodeURIComponent(match[3]));
        return gameApi(gameId, action, params, request);
      }
      return gameApi(gameId, action, params, request);
    }
    return errorResponse('静态版本没有这个接口：' + apiPath, 404);
  }

  window.fetch = async function staticFetch(input, init) {
    const request = input instanceof Request ? input : new Request(input, init);
    const url = new URL(request.url, location.href);
    let apiPath = url.pathname;
    if (BASE && apiPath.startsWith(BASE)) apiPath = apiPath.slice(BASE.length) || '/';
    if (apiPath.startsWith('/api/')) {
      try {
        return await apiResponse(request, apiPath, url);
      } catch (error) {
        return errorResponse(error && error.message ? error.message : String(error), 500);
      }
    }
    return nativeFetch(request);
  };
})();
