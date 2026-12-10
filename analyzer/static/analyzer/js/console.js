(function () {
  const state = {
    activeRunId: null,
    activeRunData: null,
    allRuns: [],
    filter: 'ALL',
    pollTimer: null,
    latencyChart: null,
    throughputChart: null,
  };

  function cssVar(name) {
    return getComputedStyle(document.documentElement).getPropertyValue(name).trim();
  }

  function getCookie(name) {
    const prefix = name + '=';
    for (const part of document.cookie.split(';')) {
      const trimmed = part.trim();
      if (trimmed.startsWith(prefix)) {
        return decodeURIComponent(trimmed.slice(prefix.length));
      }
    }
    return '';
  }

  function pillClassForStatus(status) {
    const map = {
      COMPLETED: 'ts-pill ts-pill-ok',
      RUNNING: 'ts-pill ts-pill-warn',
      PENDING: 'ts-pill ts-pill-warn',
      FAILED: 'ts-pill ts-pill-err',
      CANCELLED: 'ts-pill ts-pill-neutral',
    };
    return map[status] || 'ts-pill ts-pill-neutral';
  }

  function dotColorForStatus(status) {
    if (status === 'COMPLETED') return 'var(--status-ok)';
    if (status === 'RUNNING' || status === 'PENDING') return 'var(--status-warn)';
    if (status === 'FAILED') return 'var(--status-err)';
    return 'var(--text-muted)';
  }

  function updateStepper(status) {
    const steps = ['step-queued', 'step-validated', 'step-running', 'step-saved'];
    const activeIndex = {
      PENDING: 1,
      RUNNING: 2,
      COMPLETED: 3,
      CANCELLED: 3,
      FAILED: 2,
    }[status] ?? -1;

    steps.forEach((id, idx) => {
      const el = document.getElementById(id);
      if (!el) return;
      if (idx <= activeIndex) {
        el.style.color = status === 'FAILED' && idx === activeIndex ? 'var(--status-err)' : 'var(--text-primary)';
        el.style.fontWeight = '600';
      } else {
        el.style.color = 'var(--text-muted)';
        el.style.fontWeight = '400';
      }
    });
  }

  function renderCharts(buckets) {
    const latCanvas = document.getElementById('latency-chart');
    const thrCanvas = document.getElementById('throughput-chart');
    if (!latCanvas || !thrCanvas || typeof Chart === 'undefined') return;

    const tickColor = cssVar('--text-muted');
    const gridColor = cssVar('--border-hairline');
    const accentPrimary = cssVar('--accent-primary');
    const accentSecondary = cssVar('--accent-secondary');
    const statusOk = cssVar('--status-ok');
    const statusWarn = cssVar('--status-warn');
    const statusErr = cssVar('--status-err');

    const labels = buckets.map((b) => `${b.bucket_second}s`);
    const avgData = buckets.map((b) => b.avg_latency_ms);
    const p95Data = buckets.map((b) => b.p95_latency_ms);
    const maxData = buckets.map((b) => b.max_latency_ms);
    const okData = buckets.map((b) => Math.max(0, b.request_count - b.error_count));
    const errData = buckets.map((b) => b.error_count);

    if (state.latencyChart) state.latencyChart.destroy();
    state.latencyChart = new Chart(latCanvas, {
      type: 'line',
      data: {
        labels,
        datasets: [
          {
            label: 'Avg (ms)',
            data: avgData,
            borderColor: accentSecondary,
            backgroundColor: cssVar('--accent-secondary-soft'),
            tension: 0.35,
            fill: true,
            borderWidth: 2,
            pointRadius: 3,
          },
          {
            label: 'p95 (ms)',
            data: p95Data,
            borderColor: accentPrimary,
            tension: 0.35,
            borderWidth: 2,
            pointRadius: 3,
          },
          {
            label: 'Max (ms)',
            data: maxData,
            borderColor: statusWarn,
            borderDash: [4, 4],
            tension: 0.35,
            borderWidth: 1.5,
            pointRadius: 2,
          },
        ],
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        interaction: { mode: 'index', intersect: false },
        plugins: {
          legend: {
            labels: { color: tickColor, usePointStyle: true, boxWidth: 8, font: { size: 11 } },
          },
        },
        scales: {
          x: { ticks: { color: tickColor }, grid: { color: gridColor } },
          y: { beginAtZero: true, ticks: { color: tickColor }, grid: { color: gridColor } },
        },
      },
    });

    if (state.throughputChart) state.throughputChart.destroy();
    state.throughputChart = new Chart(thrCanvas, {
      type: 'bar',
      data: {
        labels,
        datasets: [
          { label: '2xx/3xx OK', data: okData, backgroundColor: statusOk, borderRadius: 3 },
          { label: 'Errors', data: errData, backgroundColor: statusErr, borderRadius: 3 },
        ],
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        plugins: {
          legend: {
            labels: { color: tickColor, usePointStyle: true, boxWidth: 8, font: { size: 11 } },
          },
        },
        scales: {
          x: { stacked: true, ticks: { color: tickColor }, grid: { color: gridColor } },
          y: { stacked: true, beginAtZero: true, ticks: { color: tickColor }, grid: { color: gridColor } },
        },
      },
    });
  }

  function renderBucketTable(buckets) {
    const tbody = document.getElementById('bucket-table-body');
    if (!tbody) return;
    tbody.replaceChildren();

    if (!buckets.length) {
      const tr = document.createElement('tr');
      const td = document.createElement('td');
      td.colSpan = 7;
      td.className = 'py-4 text-center text-xs';
      td.style.color = 'var(--text-muted)';
      td.textContent = 'No metric buckets recorded yet.';
      tr.appendChild(td);
      tbody.appendChild(tr);
      return;
    }

    for (const b of buckets) {
      const tr = document.createElement('tr');
      tr.style.borderTop = '1px solid var(--border-hairline)';

      const cells = [
        `${b.bucket_second}s`,
        String(b.request_count),
        String(b.error_count),
        `${b.min_latency_ms.toFixed(1)} ms`,
        `${b.avg_latency_ms.toFixed(1)} ms`,
        `${b.p95_latency_ms.toFixed(1)} ms`,
        `${b.max_latency_ms.toFixed(1)} ms`,
      ];

      cells.forEach((val, idx) => {
        const td = document.createElement('td');
        td.className = 'py-2 px-2 font-mono text-xs tabular-nums';
        if (idx === 2 && b.error_count > 0) {
          td.style.color = 'var(--status-err)';
          td.style.fontWeight = '600';
        }
        td.textContent = val;
        tr.appendChild(td);
      });

      tbody.appendChild(tr);
    }
  }

  function renderRunDetails(run) {
    state.activeRunData = run;
    const emptyEl = document.getElementById('empty-state');
    const detailEl = document.getElementById('run-detail-panel');
    if (emptyEl) emptyEl.classList.add('hidden');
    if (detailEl) detailEl.classList.remove('hidden');

    const buckets = run.buckets || [];
    document.getElementById('active-url').textContent = `${run.method} ${run.target_url}`;
    document.getElementById('active-id').textContent = run.id;
    document.getElementById('active-config').textContent = `${run.total_requests} requests · ${run.concurrency} workers`;

    const badge = document.getElementById('status-badge');
    badge.textContent = run.status;
    badge.className = pillClassForStatus(run.status);
    updateStepper(run.status);

    const isActive = run.status === 'PENDING' || run.status === 'RUNNING';
    document.getElementById('cancel-btn').disabled = !isActive;

    let durationSec = 0;
    if (run.started_at && run.finished_at) {
      durationSec = Math.max(0.1, (new Date(run.finished_at) - new Date(run.started_at)) / 1000);
      document.getElementById('kpi-duration').textContent = `${durationSec.toFixed(2)}s`;
    } else {
      document.getElementById('kpi-duration').textContent = isActive ? 'Running...' : '—';
    }

    const totalSent = buckets.reduce((sum, b) => sum + b.request_count, 0);
    const totalErrors = buckets.reduce((sum, b) => sum + b.error_count, 0);
    const errorRate = totalSent > 0 ? (totalErrors / totalSent) * 100 : 0;
    const healthPct = totalSent > 0 ? 100 - errorRate : 0;

    const rps = durationSec > 0 ? totalSent / durationSec : 0;
    const peakP95 = buckets.length ? Math.max(...buckets.map((b) => b.p95_latency_ms)) : 0;
    const minLat = buckets.length ? Math.min(...buckets.map((b) => b.min_latency_ms)) : 0;
    const maxLat = buckets.length ? Math.max(...buckets.map((b) => b.max_latency_ms)) : 0;
    const avgLat = totalSent > 0
      ? buckets.reduce((sum, b) => sum + b.avg_latency_ms * b.request_count, 0) / totalSent
      : 0;

    document.getElementById('kpi-total').textContent = totalSent.toLocaleString();
    document.getElementById('kpi-rps').textContent = durationSec > 0 ? `${rps.toFixed(1)}/s` : '—';
    document.getElementById('kpi-p95').textContent = buckets.length ? `${peakP95.toFixed(0)} ms` : '—';
    document.getElementById('kpi-avg').textContent = buckets.length ? `${avgLat.toFixed(0)} ms` : '—';

    const errEl = document.getElementById('kpi-errors');
    errEl.textContent = `${errorRate.toFixed(1)}%`;
    errEl.style.color = errorRate > 0 ? 'var(--status-err)' : 'var(--status-ok)';
    document.getElementById('kpi-error-count').textContent = `${totalErrors} failed`;

    // Circular Health Ring (r=22 => C ≈ 138.2)
    const ring = document.getElementById('gauge-ring');
    const circumference = 138.2;
    ring.style.strokeDashoffset = totalSent > 0 ? circumference - (circumference * healthPct) / 100 : circumference;
    ring.style.stroke = healthPct >= 95 ? 'var(--status-ok)' : healthPct >= 75 ? 'var(--status-warn)' : 'var(--status-err)';
    document.getElementById('gauge-pct').textContent = totalSent > 0 ? `${healthPct.toFixed(0)}%` : '—';

    const verdict = document.getElementById('health-verdict');
    if (run.status === 'FAILED') {
      verdict.textContent = run.error_message || 'Execution failed before metrics could complete.';
    } else if (isActive) {
      verdict.textContent = 'Celery workers are dispatching traffic and batching 1-second buckets...';
    } else if (totalSent === 0) {
      verdict.textContent = 'Run finished with no recorded request buckets.';
    } else if (totalErrors === 0) {
      verdict.textContent = `Target handled ${totalSent} requests cleanly with zero failed responses.`;
    } else {
      verdict.textContent = `${totalErrors} of ${totalSent} requests failed (${errorRate.toFixed(1)}% error rate).`;
    }

    // Spectrum Ruler
    document.getElementById('spread-min').textContent = buckets.length ? `${minLat.toFixed(1)} ms` : '—';
    document.getElementById('spread-avg').textContent = buckets.length ? `${avgLat.toFixed(1)} ms` : '—';
    document.getElementById('spread-p95').textContent = buckets.length ? `${peakP95.toFixed(1)} ms` : '—';
    document.getElementById('spread-max').textContent = buckets.length ? `${maxLat.toFixed(1)} ms` : '—';

    const dots = [
      ['dot-min', minLat],
      ['dot-avg', avgLat],
      ['dot-p95', peakP95],
      ['dot-max', maxLat],
    ];
    if (maxLat > 0) {
      document.getElementById('ruler-fill').style.width = `${Math.min(98, (peakP95 / maxLat) * 100)}%`;
      for (const [id, val] of dots) {
        const el = document.getElementById(id);
        el.classList.remove('hidden');
        el.style.left = `calc(${Math.min(98, Math.max(2, (val / maxLat) * 100))}% - 6px)`;
      }
    } else {
      document.getElementById('ruler-fill').style.width = '0%';
      for (const [id] of dots) {
        document.getElementById(id).classList.add('hidden');
      }
    }

    renderCharts(buckets);
    renderBucketTable(buckets);
  }

  function renderHistory() {
    const container = document.getElementById('history-list');
    if (!container) return;
    container.replaceChildren();

    const filtered = state.allRuns.filter((run) => {
      if (state.filter === 'ALL') return true;
      if (state.filter === 'FAILED') return run.status === 'FAILED' || run.status === 'CANCELLED';
      return run.status === state.filter;
    });

    const countEl = document.getElementById('history-count');
    if (countEl) countEl.textContent = `${filtered.length} shown`;

    if (!filtered.length) {
      const p = document.createElement('p');
      p.className = 'text-xs py-4';
      p.style.color = 'var(--text-muted)';
      p.textContent = 'No runs match this filter yet.';
      container.appendChild(p);
      return;
    }

    for (const run of filtered) {
      const btn = document.createElement('button');
      btn.type = 'button';
      const selected = run.id === state.activeRunId;
      btn.className = 'w-full text-left py-2.5 px-2.5 rounded-md transition';
      btn.style.backgroundColor = selected ? 'var(--accent-primary-soft)' : 'transparent';

      const top = document.createElement('div');
      top.className = 'flex items-center justify-between gap-2';

      const urlSpan = document.createElement('span');
      urlSpan.className = 'font-mono text-xs font-medium truncate';
      urlSpan.style.color = 'var(--text-primary)';
      urlSpan.textContent = `${run.method} ${run.target_url}`;

      const dot = document.createElement('span');
      dot.className = 'w-2 h-2 rounded-full shrink-0';
      dot.style.backgroundColor = dotColorForStatus(run.status);
      dot.title = run.status;

      const sub = document.createElement('p');
      sub.className = 'text-[11px] font-mono mt-0.5';
      sub.style.color = 'var(--text-muted)';
      sub.textContent = `${run.total_requests} reqs · ${run.concurrency}w · ${run.status}`;

      top.append(urlSpan, dot);
      btn.append(top, sub);
      btn.addEventListener('click', () => selectRun(run.id));
      container.appendChild(btn);
    }
  }

  async function loadHistory(autoSelectFirst = false) {
    try {
      const res = await fetch('/api/tests/');
      state.allRuns = await res.json();
      if (autoSelectFirst && !state.activeRunId && state.allRuns.length > 0) {
        await selectRun(state.allRuns[0].id);
      } else {
        renderHistory();
      }
    } catch {
      window.showToast('Could not fetch test history', 'err');
    }
  }

  async function selectRun(runId) {
    state.activeRunId = runId;
    if (state.pollTimer) {
      clearTimeout(state.pollTimer);
      state.pollTimer = null;
    }
    renderHistory();
    await pollRun(runId);
  }

  async function pollRun(runId) {
    const res = await fetch(`/api/tests/${runId}/`);
    if (!res.ok) return;
    const run = await res.json();
    if (state.activeRunId !== runId) return;

    renderRunDetails(run);
    const isActive = run.status === 'PENDING' || run.status === 'RUNNING';
    if (isActive) {
      state.pollTimer = setTimeout(() => pollRun(runId), 1000);
    } else {
      loadHistory(false);
    }
  }

  async function submitTestForm() {
    const errorBox = document.getElementById('error-box');
    const submitBtn = document.getElementById('launch-btn');
    errorBox.classList.add('hidden');
    errorBox.textContent = '';

    const payload = {
      target_url: document.getElementById('target-url').value.trim(),
      method: document.getElementById('method').value,
      total_requests: Number(document.getElementById('total-requests').value),
      concurrency: Number(document.getElementById('concurrency').value),
    };

    submitBtn.disabled = true;
    submitBtn.textContent = 'Dispatching...';

    try {
      const res = await fetch('/api/tests/', {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
          'X-CSRFToken': getCookie('csrftoken'),
        },
        body: JSON.stringify(payload),
      });

      const data = await res.json();
      if (!res.ok) {
        const msg = data.target_url?.[0] || data.detail || JSON.stringify(data);
        errorBox.textContent = `Blocked / Validation Error: ${msg}`;
        errorBox.classList.remove('hidden');
        window.showToast('Request blocked by validator', 'err');
        return;
      }

      window.showToast('Load test queued in Celery', 'ok');
      await loadHistory(false);
      await selectRun(data.id);
    } catch {
      errorBox.textContent = 'Network error while reaching /api/tests/.';
      errorBox.classList.remove('hidden');
    } finally {
      submitBtn.disabled = false;
      submitBtn.textContent = 'Run Test';
    }
  }

  document.addEventListener('DOMContentLoaded', () => {
    const form = document.getElementById('test-form');
    if (form) {
      form.addEventListener('submit', (e) => {
        e.preventDefault();
        submitTestForm();
      });
    }

    // Ctrl+Enter / Cmd+Enter shortcut inside URL input
    const urlInput = document.getElementById('target-url');
    if (urlInput) {
      urlInput.addEventListener('keydown', (e) => {
        if ((e.metaKey || e.ctrlKey) && e.key === 'Enter') {
          e.preventDefault();
          submitTestForm();
        }
      });
    }

    const cancelBtn = document.getElementById('cancel-btn');
    if (cancelBtn) {
      cancelBtn.addEventListener('click', async () => {
        if (!state.activeRunId) return;
        const res = await fetch(`/api/tests/${state.activeRunId}/cancel/`, {
          method: 'POST',
          headers: { 'X-CSRFToken': getCookie('csrftoken') },
        });
        if (res.ok) {
          window.showToast('Cancellation flag written to Redis', 'info');
        }
      });
    }

    const copyBtn = document.getElementById('copy-id-btn');
    if (copyBtn) {
      copyBtn.addEventListener('click', async () => {
        const idText = document.getElementById('active-id')?.textContent;
        if (!idText) return;
        try {
          await navigator.clipboard.writeText(idText);
          window.showToast('Run UUID copied to clipboard', 'ok');
        } catch {
          window.showToast('Copy failed', 'err');
        }
      });
    }

    document.querySelectorAll('.preset-btn').forEach((btn) => {
      btn.addEventListener('click', () => {
        document.getElementById('target-url').value = btn.dataset.url;
        document.getElementById('total-requests').value = btn.dataset.req;
        document.getElementById('concurrency').value = btn.dataset.conc;
        document.getElementById('error-box').classList.add('hidden');
      });
    });

    document.querySelectorAll('.filter-btn').forEach((btn) => {
      btn.addEventListener('click', () => {
        state.filter = btn.dataset.filter;
        document.querySelectorAll('.filter-btn').forEach((b) => {
          const active = b === btn;
          b.style.backgroundColor = active ? 'var(--bg-hover)' : 'transparent';
          b.style.color = active ? 'var(--text-primary)' : 'var(--text-muted)';
          b.style.fontWeight = active ? '600' : '400';
        });
        renderHistory();
      });
    });

    window.addEventListener('trafficscope:themechange', () => {
      renderCharts(state.activeRunData ? state.activeRunData.buckets || [] : []);
    });

    loadHistory(true);
  });
})();
