/** Background refresh gate: one round in flight, no stack on stall, timed fetches.
 *
 * In-flight clears in `finally` on success, error, timeout, and abort.
 */
(function (root) {
    const inflight = Object.create(null);
    const FETCH_MS = 8000;
    const wakeBound = Object.create(null);

    function canBackground() {
        if (typeof document !== 'undefined' && document.hidden) return false;
        if (typeof navigator !== 'undefined' && navigator.onLine === false) return false;
        return true;
    }

    async function run(name, fn, opts) {
        opts = opts || {};
        if (!opts.force && !canBackground()) return;
        if (inflight[name]) return;
        inflight[name] = true;
        try {
            return await fn();
        } finally {
            inflight[name] = false;
        }
    }

    async function fetchTimeout(url, opts) {
        opts = opts || {};
        const ms = opts.timeoutMs != null ? opts.timeoutMs : FETCH_MS;
        const parent = opts.signal;
        const ctrl = new AbortController();
        const timer = setTimeout(function () { ctrl.abort(); }, ms);
        if (parent) {
            if (parent.aborted) ctrl.abort();
            else parent.addEventListener('abort', function () { ctrl.abort(); }, { once: true });
        }
        try {
            const copy = {};
            Object.keys(opts).forEach(function (k) {
                if (k !== 'timeoutMs' && k !== 'signal') copy[k] = opts[k];
            });
            copy.signal = ctrl.signal;
            return await fetch(url, copy);
        } finally {
            clearTimeout(timer);
        }
    }

    function retryAfterSeconds(res, body) {
        let n = 0;
        const h = res && res.headers && res.headers.get && res.headers.get('Retry-After');
        if (h) {
            const trimmed = String(h).trim();
            const asInt = parseInt(trimmed, 10);
            if (String(asInt) === trimmed) n = asInt;
            else {
                const when = Date.parse(trimmed);
                if (!isNaN(when)) n = Math.ceil((when - Date.now()) / 1000);
            }
        }
        if (!n && body && typeof body.retry_after === 'number') n = body.retry_after;
        if (!n) n = 1;
        if (n < 1) n = 1;
        if (n > 60) n = 60;
        return n;
    }

    function bindWake(name, fn) {
        if (wakeBound[name]) return;
        wakeBound[name] = true;
        const kick = function () { run(name, fn); };
        document.addEventListener('visibilitychange', function () {
            if (!document.hidden) kick();
        });
        root.addEventListener('online', kick);
    }

    root.lpRefresh = {
        run: run,
        fetch: fetchTimeout,
        retryAfterSeconds: retryAfterSeconds,
        bindWake: bindWake,
        canBackground: canBackground,
    };
})(window);
