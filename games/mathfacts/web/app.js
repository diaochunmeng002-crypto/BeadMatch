/* 串珠算术：两个颜色、两个数量，直接问一共几颗。 */

window.__mathfacts_loaded = true;

const COLORS = {
  Y: { name: '黄色', css: '#f2c231' },
  G: { name: '绿色', css: '#4caf50' },
  R: { name: '红色', css: '#e5484d' },
  P: { name: '紫色', css: '#9b59d0' },
  B: { name: '蓝色', css: '#3b82f6' },
  O: { name: '橙色', css: '#f2811d' },
};

const $ = (id) => document.getElementById(id);
const API = window.API_BASE || '/api/mathfacts';
const WANT_ID = (() => {
  try {
    const q = new URLSearchParams(location.search);
    return (q.get('p') || q.get('puzzle') || '').trim();
  } catch (e) {
    return '';
  }
})();

const state = { card: null };

function setStatus(text) { $('status').textContent = text; }

let toastTimer = null;
function toast(text) {
  const el = $('toast');
  el.textContent = text;
  el.classList.add('show');
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => el.classList.remove('show'), 2200);
}

function speak(text) {
  if (!('speechSynthesis' in window)) return;
  const clean = (text || '').replace(/[^\u4e00-\u9fff，。、？！：；0-9A-Za-z\s+]/g, ' ').trim();
  if (!clean) return;
  window.speechSynthesis.cancel();
  const utterance = new SpeechSynthesisUtterance(clean);
  utterance.lang = 'zh-CN';
  utterance.rate = 0.95;
  window.speechSynthesis.speak(utterance);
}

async function fetchJson(url) {
  const response = await fetch(url);
  let body = null;
  try { body = await response.json(); } catch (e) { body = null; }
  if (!response.ok) {
    throw new Error((body && body.detail) || ('HTTP ' + response.status));
  }
  return body;
}

function render(p) {
  state.card = p;
  $('answer').hidden = true;
  $('answer').textContent = '';
  $('rule').textContent = p.rule;

  const box = $('materials');
  box.replaceChildren();
  const rows = p.participants || [];
  const width = Math.max(1, ...rows.map((row) => row.count)) * 40;
  rows.forEach((row) => {
    const line = document.createElement('div');
    line.className = 'material';
    const dots = document.createElement('span');
    dots.className = 'dots';
    dots.style.minWidth = width + 'px';
    for (let i = 0; i < row.count; i += 1) {
      const dot = document.createElement('span');
      dot.className = 'dot';
      dot.style.background = (COLORS[row.color] || {}).css || '#888';
      dots.appendChild(dot);
    }
    const name = document.createElement('span');
    name.className = 'name';
    name.textContent = row.name;
    const qty = document.createElement('span');
    qty.className = 'qty';
    qty.textContent = row.count + ' 颗';
    line.append(dots, name, qty);
    box.appendChild(line);
  });

  $('level').value = String(p.level);
  setStatus(`${p.level_name} · ${p.left}+${p.right} · id ${p.id}`);
  if (window.plazaSetPuzzle) {
    window.plazaSetPuzzle({ id: p.id, level: p.level });
  }
}

async function loadLevels() {
  const data = await fetchJson(API + '/levels');
  const select = $('level');
  select.replaceChildren();
  (data.levels || []).forEach(({ level, name, count }) => {
    const option = document.createElement('option');
    option.value = String(level);
    option.textContent = `${name}（${count} 道题）`;
    select.appendChild(option);
  });
  if (!select.options.length) throw new Error('题库是空的');
}

async function loadNext(level, opts = {}) {
  const after = opts.after ? '&after=' + encodeURIComponent(opts.after) : '';
  render(await fetchJson(
    API + '/next?level=' + encodeURIComponent(level) + after
  ));
}

async function load() {
  try {
    await loadLevels();
    if (WANT_ID) {
      try {
        render(await fetchJson(API + '/puzzles/' + encodeURIComponent(WANT_ID)));
        return;
      } catch (e) {
        toast('这个组合打不开，换成随机一题。');
      }
    }
    await loadNext($('level').options[0].value);
  } catch (e) {
    setStatus('读取失败：' + e.message);
    toast('读取失败，请确认后端已经启动。');
  }
}

$('read').addEventListener('click', () => {
  if (state.card) speak(state.card.rule);
});

$('peek').addEventListener('click', () => {
  const p = state.card;
  if (!p) return;
  const text = `${p.left} + ${p.right} = ${p.answer}`;
  $('answer').textContent = text;
  $('answer').hidden = false;
  $('peek').disabled = true;
  toast('答案是 ' + p.answer);
  speak(`答案是 ${p.answer}`);
});

$('next').addEventListener('click', () => {
  const p = state.card;
  if (!p) return;
  $('peek').disabled = false;
  loadNext(p.level, { after: p.id }).catch((e) => setStatus('下一题失败：' + e.message));
});

$('level').addEventListener('change', (event) => {
  $('peek').disabled = false;
  loadNext(event.target.value).catch((e) => setStatus('读取失败：' + e.message));
  event.target.blur();
});

window.addEventListener('keydown', (event) => {
  const tag = (event.target && event.target.tagName) || '';
  if (tag === 'SELECT' || tag === 'INPUT' || tag === 'TEXTAREA') return;
  if (event.code === 'Space') {
    event.preventDefault();
    $('read').click();
  } else if (event.key === 'Enter') {
    event.preventDefault();
    $('peek').click();
  } else if (event.key === 'ArrowRight') {
    event.preventDefault();
    $('next').click();
  }
});

load();
