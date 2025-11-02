function starHtml(rating) {
  const full = Math.floor(rating);
  const half = rating - full >= 0.5;
  let out = '';
  for (let i = 0; i < full; i++) out += '★';
  if (half) out += '☆';
  while (out.length < 5) out += '✩';
  return `<span class="rating-stars">${out}</span>`;
}

function cardHtml(s) {
  const r = s.provider?.rating_avg || 0;
  const c = s.provider?.rating_count || 0;
  const nm = s.provider?.name || 'Provider';
  const loc = s.provider?.location || '';
  return `
  <div class="col-12 col-sm-6 col-lg-4">
    <div class="p-3 bg-white service-card h-100">
      <div class="d-flex justify-content-between align-items-start">
        <h5 class="text-primary mb-2">${s.title}</h5>
        <span class="badge badge-price">₹${Number(s.base_price).toFixed(0)}</span>
      </div>
      <p class="text-muted mb-2">${s.description || ''}</p>
      <div class="d-flex align-items-center gap-2 mb-2">
        ${starHtml(r)} <small>(${c})</small>
      </div>
      <div class="d-flex justify-content-between align-items-center">
        <small><strong>${nm}</strong>${loc ? ' • ' + loc : ''}</small>
        <small>${s.duration_minutes || 60} mins</small>
      </div>
    </div>
  </div>`;
}

async function loadServices(page = 1) {
  const q = document.getElementById('q').value.trim();
  const sort = document.getElementById('sort').value;
  const res = await fetch(`/api/services?q=${encodeURIComponent(q)}&sort=${encodeURIComponent(sort)}&page=${page}&page_size=12`);
  const data = await res.json();
  const grid = document.getElementById('servicesGrid');
  grid.innerHTML = '';
  data.items.forEach(s => grid.insertAdjacentHTML('beforeend', cardHtml(s)));

  const pages = Math.ceil(data.total / data.page_size) || 1;
  const pager = document.getElementById('pager');
  pager.innerHTML = '';
  for (let p = 1; p <= pages; p++) {
    const btn = document.createElement('button');
    btn.textContent = p;
    btn.className = `btn ${p === data.page ? 'btn-primary' : 'btn-outline-primary'}`;
    btn.onclick = () => loadServices(p);
    pager.appendChild(btn);
  }
}

async function loadRecommended() {
  const res = await fetch('/api/services/recommended?limit=12');
  const data = await res.json();
  const grid = document.getElementById('servicesGrid');
  grid.innerHTML = '';
  data.items.forEach(s => grid.insertAdjacentHTML('beforeend', cardHtml(s)));
}

window.addEventListener('DOMContentLoaded', () => {
  document.getElementById('btnSearch').addEventListener('click', () => loadServices(1));
  document.getElementById('sort').addEventListener('change', () => loadServices(1));
  // Load recommended list first for a nice initial view
  loadRecommended();
});
