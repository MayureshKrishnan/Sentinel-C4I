/**
 * Sentinel V3 Shared Frontend Runtime Utilities
 * - HTML XSS escaping
 * - Authenticated Bearer JWT fetch wrapper with 401 session redirect
 * - Resilient WebSocket + SSE real-time subscription
 */
(function (global) {
  function escapeHtml(value) {
    if (value === null || value === undefined) return '';
    return String(value)
      .replace(/&/g, '&amp;')
      .replace(/</g, '&lt;')
      .replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;')
      .replace(/'/g, '&#39;');
  }

  function getAuthToken() {
    try {
      return localStorage.getItem('sentinel_token') || '';
    } catch (e) {
      return '';
    }
  }

  async function authFetch(url, options = {}) {
    const token = getAuthToken();
    const headers = Object.assign({}, options.headers || {});
    if (token && !headers['Authorization']) {
      headers['Authorization'] = `Bearer ${token}`;
    }
    const resp = await fetch(url, Object.assign({}, options, { headers }));
    if (resp.status === 401) {
      try {
        localStorage.removeItem('sentinel_auth');
        localStorage.removeItem('sentinel_token');
      } catch (e) {}
      if (!window.location.pathname.endsWith('/login.html') && !window.location.pathname.endsWith('/login')) {
        window.location.href = '/login.html?reason=session_expired';
      }
    }
    return resp;
  }

  function connectRealtime(apiBase, onMessage, onStatusChange) {
    let ws = null;
    let sse = null;
    let reconnectTimer = null;

    const handlePayload = (raw) => {
      try {
        const data = typeof raw === 'string' ? JSON.parse(raw) : raw;
        if (onMessage) onMessage(data);
      } catch (e) {}
    };

    function startSSE() {
      if (sse) return;
      try {
        sse = new EventSource(`${apiBase}/api/v1/events/stream`);
        sse.onopen = () => { if (onStatusChange) onStatusChange('SSE_LIVE'); };
        sse.onmessage = (ev) => handlePayload(ev.data);
        sse.onerror = () => { if (onStatusChange) onStatusChange('RECONNECTING'); };
      } catch (e) {}
    }

    function startWS() {
      const wsProto = window.location.protocol === 'https:' ? 'wss:' : 'ws:';
      const wsUrl = `${wsProto}//${window.location.host}/ws/dashboard`;
      try {
        ws = new WebSocket(wsUrl);
        ws.onopen = () => {
          if (onStatusChange) onStatusChange('WS_LIVE');
          if (sse) { try { sse.close(); } catch (e) {} sse = null; }
        };
        ws.onmessage = (ev) => handlePayload(ev.data);
        ws.onclose = () => {
          startSSE();
          clearTimeout(reconnectTimer);
          reconnectTimer = setTimeout(startWS, 6000);
        };
        ws.onerror = () => {
          try { ws.close(); } catch (e) {}
        };
      } catch (e) {
        startSSE();
      }
    }

    startWS();
    return {
      close: () => {
        clearTimeout(reconnectTimer);
        if (ws) try { ws.close(); } catch (e) {}
        if (sse) try { sse.close(); } catch (e) {}
      }
    };
  }

  global.SentinelCommon = {
    escapeHtml,
    getAuthToken,
    authFetch,
    connectRealtime,
  };
})(window);
