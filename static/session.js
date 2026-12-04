// An idle tab must not keep the server session alive.
(() => {
    const data = document.body.dataset;
    if (!data.sessionStatus) return;
    let timer, lastTouch = Date.now(), busy = false;
    const schedule = seconds => {
        clearTimeout(timer);
        timer = setTimeout(() => check(false), Math.max(1000, seconds * 1000));
    };
    async function check(activity) {
        if (busy) return;
        busy = true;
        try {
            const response = await fetch(activity ? data.sessionActivity : data.sessionStatus, {
                method: activity ? 'POST' : 'GET',
                credentials: 'same-origin',
                cache: 'no-store',
                ...(activity ? {body: new URLSearchParams({csrf: data.sessionCsrf})} : {})
            });
            if (response.status === 401 || response.status === 403 || response.redirected) {
                window.location.replace(data.sessionLogin);
                return;
            }
            if (!response.ok) throw new Error('Session status unavailable');
            const state = await response.json();
            schedule(state.remaining);
        } catch {
            // Retry status only. Network failures are never treated as authenticated activity.
            schedule(15);
        } finally {
            busy = false;
        }
    }
    function activity(event) {
        if (!event.isTrusted || document.hidden || Date.now() - lastTouch < 30000) return;
        lastTouch = Date.now();
        check(true);
    }
    for (const event of ['pointerdown', 'keydown', 'scroll', 'input']) {
        document.addEventListener(event, activity, {passive: true});
    }
    document.addEventListener('visibilitychange', () => {
        if (!document.hidden) check(false);
    });
    window.addEventListener('pageshow', event => { if (event.persisted) check(false); });
    schedule(Number(data.sessionRemaining) || 1);
})();
