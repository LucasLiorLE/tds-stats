from http.server import BaseHTTPRequestHandler, HTTPServer
import json
import os
import urllib.parse

# Load tower data safely
towers = {}
stats_path = os.path.join("towers", "stats.json")
misc_path = os.path.join("towers", "misc.json")
misc_data = {}

if os.path.exists(stats_path):
    with open(stats_path, "r", encoding="utf-8") as f:
        towers = json.load(f)

if os.path.exists(misc_path):
    with open(misc_path, "r", encoding="utf-8") as f:
        misc_data = json.load(f)

# Serialize python dict to JSON string for client-side JavaScript
TOWERS_JSON = json.dumps(towers)
MISC_JSON = json.dumps(misc_data)


HTML_PAGE = f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <title>TDS Tower Stats</title>
  <style>
    * {{ box-sizing: border-box; margin: 0; padding: 0; }}

    body {{
      font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Helvetica, Arial, sans-serif;
      background: #121214;
      color: #e4e4e7;
      max-width: 1100px;
      margin: 40px auto;
      padding: 24px;
    }}

    header {{
      margin-bottom: 32px;
      border-bottom: 1px solid #27272a;
      padding-bottom: 16px;
    }}

    h1 {{
      color: #ffffff;
      font-size: 28px;
      font-weight: 600;
      margin-bottom: 8px;
    }}

    .subtitle {{
      color: #a1a1aa;
      font-size: 14px;
    }}

    .back-link {{
      display: inline-block;
      color: #a1a1aa;
      text-decoration: none;
      margin-bottom: 16px;
      font-size: 14px;
    }}

    .back-link:hover {{
      color: #ffffff;
    }}

    .grid {{
      display: grid;
      grid-template-columns: repeat(auto-fill, minmax(340px, 1fr));
      gap: 16px;
    }}

    .card {{
      background: #1c1c1f;
      border: 1px solid #27272a;
      border-radius: 8px;
      padding: 20px;
      display: flex;
      flex-direction: column;
      gap: 16px;
    }}

    .card-header {{
      display: flex;
      justify-content: space-between;
      align-items: center;
    }}

    .card-title {{
      color: #ffffff;
      font-size: 20px;
      font-weight: 600;
    }}

    .badge {{
      font-size: 12px;
      font-weight: 600;
      padding: 4px 8px;
      border-radius: 4px;
      border: 1px solid;
      text-transform: uppercase;
    }}

    .badge.starter {{ background: #064e3b; color: #6ee7b7; border-color: #059669; }}
    .badge.intermediate {{ background: #713f12; color: #fde047; border-color: #a16207; }}
    .badge.advanced {{ background: #1e3a5f; color: #93c5fd; border-color: #2563eb; }}
    .badge.hardcore {{ background: #581c87; color: #d8b4fe; border-color: #9333ea; }}
    .badge.evolved {{ background: #3b0764; color: #c084fc; border-color: #7e22ce; }}
    .badge.golden {{ background: #422006; color: #fbbf24; border-color: #d97706; }}
    .badge.exclusive {{ background: #7f1d1d; color: #fca5a5; border-color: #dc2626; }}
    .badge.default {{ background: #27272a; color: #a1a1aa; border-color: #3f3f46; }}

    .description {{
      color: #a1a1aa;
      font-size: 13px;
      line-height: 1.4;
    }}

    .info-grid {{
      display: grid;
      grid-template-columns: repeat(2, 1fr);
      gap: 8px;
      background: #121214;
      border: 1px solid #27272a;
      padding: 12px;
      border-radius: 6px;
      font-size: 13px;
    }}

    .info-grid div span {{
      color: #a1a1aa;
    }}

    .info-grid div strong {{
      color: #ffffff;
    }}

    .mode-toggle {{
      display: flex;
      background: #121214;
      border: 1px solid #27272a;
      border-radius: 6px;
      padding: 2px;
      gap: 2px;
    }}

    .mode-btn {{
      flex: 1;
      padding: 6px;
      border: none;
      background: transparent;
      color: #a1a1aa;
      cursor: pointer;
      border-radius: 4px;
      font-size: 13px;
      font-weight: 600;
      transition: background 0.2s ease, color 0.2s ease;
    }}

    .mode-btn:hover {{
      color: #ffffff;
    }}

    .mode-btn.active {{
      background: #27272a;
      color: #ffffff;
    }}

    .upgrades-table {{
      width: 100%;
      border-collapse: collapse;
      font-size: 13px;
    }}

    .upgrades-table th, .upgrades-table td {{
      padding: 8px 4px;
      text-align: left;
      border-bottom: 1px solid #27272a;
    }}

    .upgrades-table th {{
      color: #a1a1aa;
      font-weight: 600;
      font-size: 12px;
    }}

    .upgrades-table td {{
      color: #e4e4e7;
    }}

    .upgrades-table tr:last-child td {{
      border-bottom: none;
    }}

    .stat-tag {{
      display: inline-block;
      padding: 2px 6px;
      border-radius: 3px;
      font-size: 11px;
      margin-right: 4px;
      margin-bottom: 2px;
    }}

    .stat-tag.regular {{ background: #3f3f46; color: #e4e4e7; }}
    .stat-tag.bomb {{ background: #7c2d12; color: #fdba74; }}
    .stat-tag.collision {{ background: #713f12; color: #fde047; }}
    .stat-tag.melee {{ background: #713f12; color: #fde047; }}
    .stat-tag.burn {{ background: #7f1d1d; color: #fca5a5; }}
    .stat-tag.poison {{ background: #14532d; color: #86efac; }}
    .stat-tag.energy {{ background: #581c87; color: #d8b4fe; }}
    .stat-tag.chill {{ background: #1e3a5f; color: #93c5fd; }}

    .tower-list {{
      display: grid;
      grid-template-columns: repeat(auto-fill, minmax(200px, 1fr));
      gap: 12px;
      margin-top: 24px;
    }}

    .tower-link {{
      display: block;
      background: #1c1c1f;
      border: 1px solid #27272a;
      border-radius: 8px;
      padding: 16px;
      color: #e4e4e7;
      text-decoration: none;
      transition: border-color 0.2s ease;
    }}

    .tower-link:hover {{
      border-color: #52525b;
    }}

    .tower-link-name {{
      font-size: 16px;
      font-weight: 600;
      color: #ffffff;
      margin-bottom: 4px;
    }}

    .tower-link-role {{
      font-size: 12px;
      color: #a1a1aa;
    }}

    .section-title {{
      color: #ffffff;
      font-size: 16px;
      font-weight: 600;
      margin: 16px 0 8px 0;
      padding-bottom: 8px;
      border-bottom: 1px solid #27272a;
    }}

    .unit-card {{
      background: #121214;
      border: 1px solid #27272a;
      border-radius: 6px;
      padding: 12px;
      margin-top: 8px;
    }}

    .unit-card-title {{
      color: #ffffff;
      font-size: 14px;
      font-weight: 600;
      margin-bottom: 8px;
    }}

    .misc-section {{
      background: #121214;
      border: 1px solid #27272a;
      border-radius: 6px;
      padding: 12px;
      margin-top: 8px;
    }}

    .misc-section-title {{
      color: #a1a1aa;
      font-size: 12px;
      font-weight: 600;
      text-transform: uppercase;
      margin-bottom: 8px;
      letter-spacing: 0.05em;
    }}

    .bullet-list {{
      list-style: none;
      padding-left: 0;
    }}

    .bullet-list li {{
      color: #e4e4e7;
      font-size: 13px;
      line-height: 1.5;
      padding: 4px 0;
      border-bottom: 1px solid #1c1c1f;
    }}

    .bullet-list li:last-child {{
      border-bottom: none;
    }}

    .bullet-list .nested {{
      padding-left: 16px;
      margin-top: 4px;
    }}

    .bullet-list .nested li {{
      color: #a1a1aa;
      font-size: 12px;
    }}

    @media (max-width: 480px) {{
      body {{ margin: 20px auto; padding: 16px; }}
      .grid {{ grid-template-columns: 1fr; }}
      .tower-list {{ grid-template-columns: 1fr; }}
    }}
  </style>
</head>
<body>

  <header>
    <h1 id="page-title">Tower Stats</h1>
    <p class="subtitle" id="page-subtitle">Stat cards and upgrade progression</p>
  </header>

  <div id="content"></div>

  <script>
    const towersData = {TOWERS_JSON};
    const miscData = {MISC_JSON};

    function getBadgeClass(category) {{
      if (!category) return 'default';
      const c = category.toLowerCase();
      if (c.includes('starter')) return 'starter';
      if (c.includes('intermediate')) return 'intermediate';
      if (c.includes('advanced')) return 'advanced';
      if (c.includes('hardcore')) return 'hardcore';
      if (c.includes('evolved')) return 'evolved';
      if (c.includes('golden')) return 'golden';
      if (c.includes('exclusive')) return 'exclusive';
      return 'default';
    }}

    function renderDamageCell(val) {{
      if (!val || val === null) return 'N/A';
      if (typeof val === 'object' && !Array.isArray(val)) {{
        return Object.entries(val).map(([type, value]) => 
          `<span class="stat-tag ${{type}}">${{type.charAt(0).toUpperCase() + type.slice(1)}}: ${{value}}</span>`
        ).join(' ');
      }}
      return val;
    }}

    function renderScalar(val) {{
      if (val === null || val === undefined) return 'N/A';
      return val;
    }}

    function renderBulletList(items) {{
      if (!items || !items.length) return '';
      let html = '<ul class="bullet-list">';
      items.forEach(item => {{
        html += `<li>${{item.text}}${{item.children && item.children.length ? renderBulletList(item.children) : ''}}</li>`;
      }});
      html += '</ul>';
      return html;
    }}

    function renderMiscSection(title, data) {{
      if (!data) return '';
      let content = '';
      if (Array.isArray(data)) {{
        content = renderBulletList(data);
      }} else if (typeof data === 'string') {{
        content = `<p class="description">${{data}}</p>`;
      }} else {{
        content = `<pre class="description">${{JSON.stringify(data, null, 2)}}</pre>`;
      }}
      if (!content) return '';
      return `
        <div class="misc-section">
          <div class="misc-section-title">${{title}}</div>
          ${{content}}
        </div>
      `;
    }}

    function renderTowerList() {{
      const container = document.getElementById('content');
      container.innerHTML = '<div class="tower-list"></div>';
      const list = container.querySelector('.tower-list');

      Object.entries(towersData).forEach(([name, tower]) => {{
        const info = tower.info || {{}};
        const link = document.createElement('a');
        link.className = 'tower-link';
        link.href = '/' + encodeURIComponent(name);
        link.innerHTML = `
          <div class="tower-link-name">${{name}}</div>
          <div class="tower-link-role">${{info.role || 'Tower'}} | ${{info.category || 'Unknown'}}</div>
        `;
        list.appendChild(link);
      }});
    }}

    function buildUpgradeTable(upgrades, mode) {{
      if (!upgrades) return '<p class="description">No upgrade data</p>';

      let rows = "";
      Object.entries(upgrades).forEach(([level, data]) => {{
        const stats = (mode === 'pvp' && data.pvp) ? data.pvp : data;

        rows += `
          <tr>
            <td><strong>${{level}}</strong></td>
            <td>${{stats.name || 'Level ' + level}}</td>
            <td>$${{stats.cost !== undefined ? stats.cost : 'N/A'}}</td>
            <td>${{renderDamageCell(stats.damage)}}</td>
            <td>${{renderScalar(stats.firerate)}}</td>
            <td>${{renderScalar(stats.range)}}</td>
            <td>${{renderDamageCell(stats.dps)}}</td>
          </tr>
        `;
      }});

      return `
        <table class="upgrades-table">
          <thead>
            <tr>
              <th>Lvl</th>
              <th>Name</th>
              <th>Cost</th>
              <th>Damage</th>
              <th>Firerate</th>
              <th>Range</th>
              <th>DPS</th>
            </tr>
          </thead>
          <tbody>${{rows}}</tbody>
        </table>
      `;
    }}

    function buildUnitTable(unitData, mode) {{
      if (!unitData || !unitData.stats) return '';

      const stats = unitData.stats;
      if (!stats.length) return '';

      let rows = "";
      stats.forEach((row, idx) => {{
        const data = (mode === 'pvp' && row.pvp) ? row.pvp : row;
        rows += `
          <tr>
            <td><strong>${{idx}}</strong></td>
            <td>${{renderDamageCell(data.damage)}}</td>
            <td>${{renderScalar(data.firerate)}}</td>
            <td>${{renderScalar(data.range)}}</td>
          </tr>
        `;
      }});

      return `
        <table class="upgrades-table">
          <thead>
            <tr>
              <th>Lvl</th>
              <th>Damage</th>
              <th>Firerate</th>
              <th>Range</th>
            </tr>
          </thead>
          <tbody>${{rows}}</tbody>
        </table>
      `;
    }}

    function renderTowerPage(towerName) {{
      const tower = towersData[towerName];
      if (!tower) {{
        document.getElementById('content').innerHTML = '<p class="description">Tower not found</p>';
        return;
      }}

      const info = tower.info || {{}};
      const misc = miscData[towerName] || {{}};
      document.getElementById('page-title').textContent = towerName;
      document.getElementById('page-subtitle').textContent = info.description || '';

      const container = document.getElementById('content');
      const badgeClass = getBadgeClass(info.category);

      // Build path tabs if paths exist
      let pathTabsHtml = '';
      let pathContentHtml = '';

      if (tower.paths && Object.keys(tower.paths).length > 0) {{
        const paths = Object.entries(tower.paths);
        pathTabsHtml = `<div class="mode-toggle">` + 
          paths.map(([pathName], idx) => 
            `<button class="mode-btn ${{idx === 0 ? 'active' : ''}}" onclick="switchPathTab('${{towerName}}', '${{pathName}}', this)">${{pathName}}</button>`
          ).join('') +
          `</div>`;

        pathContentHtml = paths.map(([pathName, pathData], idx) => 
          `<div id="path-${{towerName}}-${{pathName}}" style="display: ${{idx === 0 ? 'block' : 'none'}};">${{buildUpgradeTable(pathData, 'std')}}</div>`
        ).join('');
      }}

      // Build unit sections
      let unitsHtml = '';
      if (tower.units) {{
        Object.entries(tower.units).forEach(([unitKey, unitData]) => {{
          unitsHtml += `
            <div class="unit-card">
              <div class="unit-card-title">${{unitData.title || unitKey}}</div>
              ${{buildUnitTable(unitData, 'std')}}
            </div>
          `;
        }});
      }}

      // Build misc sections
      let miscHtml = '';
      const miscOrder = ['strategy', 'trivia', 'update_history'];
      const miscTitles = {{'strategy': 'Strategy', 'trivia': 'Trivia', 'update_history': 'Update History'}};

      miscOrder.forEach(key => {{
        if (misc[key]) {{
          miscHtml += renderMiscSection(miscTitles[key] || key, misc[key]);
        }}
      }});

      // Add any other misc sections
      Object.entries(misc).forEach(([key, data]) => {{
        if (!miscOrder.includes(key)) {{
          const title = key.split('_').map(w => w.charAt(0).toUpperCase() + w.slice(1)).join(' ');
          miscHtml += renderMiscSection(title, data);
        }}
      }});

      container.innerHTML = `
        <a href="/" class="back-link">← Back to all towers</a>
        <div class="card">
          <div class="card-header">
            <h2 class="card-title">${{towerName}}</h2>
            <span class="badge ${{badgeClass}}">${{info.category || "Tower"}}</span>
          </div>

          <p class="description">${{info.description || ""}}</p>

          <div class="info-grid">
            <div><span>Role:</span> <strong>${{info.role || "N/A"}}</strong></div>
            <div><span>Place:</span> <strong>${{info.placement || "N/A"}}</strong></div>
            <div><span>Cost:</span> <strong>$${{info.placement_cost || 0}}</strong></div>
            <div><span>Type:</span> <strong>${{info.damage_type || "N/A"}}</strong></div>
          </div>

          ${{pathTabsHtml ? pathTabsHtml : `
          <div class="mode-toggle">
            <button class="mode-btn active" onclick="switchStdPvp('${{towerName}}', 'std', this)">Standard</button>
            <button class="mode-btn" onclick="switchStdPvp('${{towerName}}', 'pvp', this)">PvP</button>
          </div>
          `}}

          ${{pathTabsHtml ? pathContentHtml : `
          <div id="upgrades-${{towerName}}">
            ${{buildUpgradeTable(tower.upgrades, 'std')}}
          </div>
          `}}

          ${{unitsHtml ? `<div class="section-title">Spawned Units</div>` + unitsHtml : ''}}

          ${{miscHtml ? `<div class="section-title">Info</div>` + miscHtml : ''}}
        </div>
      `;
    }}

    function switchStdPvp(towerName, mode, btn) {{
      const card = btn.closest('.card');
      card.querySelectorAll('.mode-btn').forEach(b => b.classList.remove('active'));
      btn.classList.add('active');
      const container = document.getElementById(`upgrades-${{towerName}}`);
      if (container) container.innerHTML = buildUpgradeTable(towersData[towerName].upgrades, mode);
    }}

    function switchPathTab(towerName, pathName, btn) {{
      const card = btn.closest('.card');
      card.querySelectorAll('.mode-btn').forEach(b => b.classList.remove('active'));
      btn.classList.add('active');

      Object.keys(towersData[towerName].paths || {{}}).forEach(pn => {{
        const el = document.getElementById(`path-${{towerName}}-${{pn}}`);
        if (el) el.style.display = 'none';
      }});

      const selected = document.getElementById(`path-${{towerName}}-${{pathName}}`);
      if (selected) selected.style.display = 'block';
    }}

    function route() {{
      const path = window.location.pathname.slice(1);
      if (path && towersData[path]) {{
        renderTowerPage(path);
      }} else {{
        renderTowerList();
      }}
    }}

    window.addEventListener('popstate', route);
    route();
  </script>
</body>
</html>
"""


class TestHandler(BaseHTTPRequestHandler):
    def do_GET(self):
        parsed = urllib.parse.urlparse(self.path)
        path = urllib.parse.unquote(parsed.path)

        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.end_headers()
        self.wfile.write(HTML_PAGE.encode("utf-8"))


if __name__ == "__main__":
    server = HTTPServer(("localhost", 8000), TestHandler)
    print("Serving on http://localhost:8000 ...")
    server.serve_forever()