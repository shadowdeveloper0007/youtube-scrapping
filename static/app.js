const grid = document.getElementById('grid');
const status = document.getElementById('status');
const q = document.getElementById('q');
const searchBtn = document.getElementById('searchBtn');
// mobile search elements (may be absent on large screens)
const qMobile = document.getElementById('qMobile');
const searchBtnMobile = document.getElementById('searchBtnMobile');
const searchFormMobile = document.getElementById('searchFormMobile');

function ytIdFromUrl(url){
  const m = url.match(/[?&]v=([\w-]+)/);
  return m ? m[1] : url.split('/').pop();
}

function thumbUrl(url){
  const id = ytIdFromUrl(url);
  return `https://i.ytimg.com/vi/${id}/hqdefault.jpg`;
}

function render(items){
  grid.innerHTML = '';
  if(!items || items.length===0){
    grid.innerHTML = '<div class="col-12 text-center text-muted">No videos found.</div>';
    return;
  }
  const frag = document.createDocumentFragment();
  items.forEach(it => {
    const col = document.createElement('div');
    col.className = 'col-12 col-md-6 col-lg-4';
    col.innerHTML = `
      <div class="card p-3 h-100">
        <div style="position:relative">
          <img class="thumb" src="${thumbUrl(it.url)}" alt="thumb">
          <div class="duration position-absolute" style="right:8px;bottom:8px">--:--</div>
        </div>
        <div class="mt-2">
          <div class="card-title">${escapeHtml(it.title)}</div>
          <div class="meta"><span class="views">${numberWithCommas(it.view_count)}</span> views</div>
          <div class="card-desc">${escapeHtml(it.description || '')}</div>
          <div class="tags mt-2" data-vid="${ytIdFromUrl(it.url)}"></div>
          <div class="mt-2 d-flex justify-content-between">
            <a class="btn btn-sm btn-outline-light" href="/video/${ytIdFromUrl(it.url)}">Watch</a>
            <a class="btn btn-sm btn-primary" href="${it.url}" target="_blank">Open on YouTube</a>
          </div>
        </div>
      </div>`;
    frag.appendChild(col);
  });
  grid.appendChild(frag);
  // NOTE: avoid fetching /api/video for every card here — that triggers many
  // yt-dlp metadata calls and can slow the server. Metadata (duration/tags)
  // will be fetched on the detail page when the user clicks a video.
  // If candidates already include duration/tags in the DB, they will be shown
  // via the server response; otherwise we keep placeholders to avoid extra load.
}

function numberWithCommas(x){return x.toString().replace(/\B(?=(\d{3})+(?!\d))/g, ",");}
function escapeHtml(s){return (s||'').replace(/[&<>"']/g, c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":"&#39;"})[c]);}

async function loadCandidates(){
  status.innerHTML = '<span class="spinner-border spinner-border-sm me-2" role="status" aria-hidden="true"></span>Loading local candidates...';
  const r = await fetch('/api/candidates');
  const data = await r.json();
  status.innerHTML = `Local candidates (${data.length})`;
  render(data);
}

// config UI
async function loadConfig(){
  try{
    const r = await fetch('/api/config');
    const cfg = await r.json();
    document.getElementById('cfg_max_videos').value = cfg.max_videos || '';
    document.getElementById('cfg_min_views').value = cfg.min_view_count || '';
    document.getElementById('cfg_watermarks').value = (cfg.watermark_keywords || []).join && (cfg.watermark_keywords.join(',')) || cfg.watermark_keywords || '';
  }catch(e){console.warn('config load failed', e)}
}

document.getElementById('saveSettings')?.addEventListener('click', async ()=>{
  const out = {
    max_videos: Number(document.getElementById('cfg_max_videos').value) || undefined,
    min_view_count: Number(document.getElementById('cfg_min_views').value) || undefined,
    watermark_keywords: document.getElementById('cfg_watermarks').value.split(',').map(s=>s.trim()).filter(Boolean)
  };
  try{
    const r = await fetch('/api/config', {method:'POST', headers:{'Content-Type':'application/json'}, body: JSON.stringify(out)});
    const data = await r.json();
    if(r.ok){
      // update local UI
      // note: settings no longer include a default query; searches are entered on the home page
      // hide modal
      const modalEl = document.getElementById('settingsModal');
      const bs = window.bootstrap.Modal.getInstance(modalEl) || new window.bootstrap.Modal(modalEl);
      bs.hide();
      // optionally run a search with new settings
    }else{
      alert('Failed to save settings: '+(data.error||'unknown'))
    }
  }catch(e){alert('Failed to save settings: '+e.message)}
});

function formatDuration(seconds){
  seconds = Number(seconds) || 0;
  const h = Math.floor(seconds/3600);
  const m = Math.floor((seconds%3600)/60);
  const s = Math.floor(seconds%60);
  if(h>0) return `${h}:${String(m).padStart(2,'0')}:${String(s).padStart(2,'0')}`;
  return `${m}:${String(s).padStart(2,'0')}`;
}

async function loadHistory(){
  try{
    const r = await fetch('/api/history');
    const data = await r.json();
    renderHistory(data);
  }catch(e){
    console.warn('history load failed', e);
  }
}

function renderHistory(items){
  const containers = [document.getElementById('historyList'), document.getElementById('historyListMobile')].filter(Boolean);
  containers.forEach(c => c.innerHTML = '');
  if(!items || items.length===0){
    containers.forEach(c => c.innerHTML = '<div class="text-muted">No history yet.</div>');
    return;
  }
  items.forEach(it => {
    const btn = document.createElement('button');
    btn.type = 'button';
    btn.className = 'list-group-item list-group-item-action';
    btn.innerHTML = `<div class="history-query">${escapeHtml(it.query)}</div><div class="history-time">${escapeHtml(it.created_at)}</div>`;
    btn.addEventListener('click', ()=>{
      document.getElementById('q').value = it.query;
      doSearch(it.query);
      // close offcanvas if present
      const off = document.getElementById('historyOffcanvas');
      if(off && window.bootstrap){
        const bs = window.bootstrap.Offcanvas.getInstance(off) || new window.bootstrap.Offcanvas(off);
        bs.hide();
      }
    });
    containers.forEach(c => c.appendChild(btn.cloneNode(true)));
  });
}

document.getElementById('clearHistory')?.addEventListener('click', async ()=>{
  if(!confirm('Clear search history?')) return;
  await fetch('/api/history/clear', {method:'POST'});
  loadHistory();
});

document.getElementById('refreshHistory')?.addEventListener('click', ()=>loadHistory());
document.getElementById('clearHistoryMobile')?.addEventListener('click', async ()=>{ if(confirm('Clear search history?')){ await fetch('/api/history/clear',{method:'POST'}); loadHistory(); } });
document.getElementById('refreshHistoryMobile')?.addEventListener('click', ()=>loadHistory());

async function doSearch(query){
  status.innerHTML = '<span class="spinner-border spinner-border-sm me-2" role="status" aria-hidden="true"></span>' + `Searching YouTube for “${escapeHtml(query)}”...`;
  // disable both desktop and mobile search buttons (if present)
  searchBtn.disabled = true;
  if(searchBtnMobile) searchBtnMobile.disabled = true;
  try{
    const r = await fetch('/api/search', {method:'POST', headers:{'Content-Type':'application/json'}, body: JSON.stringify({query})});
    const data = await r.json();
    if(r.ok){
      status.textContent = `Search results (${data.length})`;
      render(data);
    }else{
      status.textContent = data.error || 'Search failed';
      render([]);
    }
  }catch(e){
    status.textContent = 'Search error: '+e.message;
    render([]);
  }finally{
    searchBtn.disabled = false;
    if(searchBtnMobile) searchBtnMobile.disabled = false;
  }
}

// wire desktop search form
const searchForm = document.getElementById('searchForm');
searchForm?.addEventListener('submit', (e)=>{
  e.preventDefault();
  const val = q.value.trim();
  if(!val) return loadCandidates();
  doSearch(val);
});

// wire mobile search form if present
searchFormMobile?.addEventListener('submit', (e)=>{
  e.preventDefault();
  const val = (qMobile && qMobile.value) ? qMobile.value.trim() : '';
  if(!val) return loadCandidates();
  // mirror query into desktop input for consistency
  if(q) q.value = val;
  doSearch(val);
});

// on load
loadCandidates();
loadHistory();
loadConfig();
