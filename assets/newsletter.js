// Shared by RAW, MPC and TayPE. Load the signup drawer only on request.
(() => {
    const link = document.querySelector('a[data-newsletter]');
    if (!link) return;

    const status = document.createElement('span');
    status.setAttribute('role', 'status');
    status.style.gridColumn = '1 / -1';
    status.hidden = true;
    link.after(status);
    link.setAttribute('aria-haspopup', 'dialog');

    let busy = false;

    // The Moonbase drawer is mounted outside the page content. Restore
    // keyboard focus when its close animation finishes and the page is active.
    function watchDrawer(onOpen) {
        let drawer;
        const observer = new MutationObserver(() => {
            if (!drawer) {
                drawer = document.querySelector('#moonbase [role="dialog"], [role="dialog"][aria-modal="true"]');
                if (drawer) onOpen();
                return;
            }
            if (drawer.isConnected) return;
            observer.disconnect();
            requestAnimationFrame(() => {
                if (document.activeElement === document.body) link.focus({ preventScroll: true });
            });
        });
        observer.observe(document.body, { childList: true, subtree: true });
        return observer;
    }

    async function openNewsletter() {
        if (busy) return;
        busy = true;
        link.focus({ preventScroll: true });
        link.setAttribute('aria-busy', 'true');
        link.style.cursor = 'progress';
        status.hidden = true;
        let observer;
        let timer;
        try {
            const ready = import('./storefront.js').then(module => module.storefront);
            const timeout = new Promise((_, reject) => {
                timer = setTimeout(reject, 15000);
            });
            const storefront = await Promise.race([ready, timeout]);
            const opened = new Promise(resolve => { observer = watchDrawer(resolve); });
            await Promise.race([Promise.all([storefront.subscribe(), opened]), timeout]);
            status.textContent = '';
        } catch {
            observer?.disconnect();
            status.hidden = false;
            // A partially loaded widget can leave its global stub behind.
            // A fresh page is needed to retry in that case.
            status.textContent = ' Couldn’t open the newsletter. ';
            const retry = document.createElement('a');
            retry.href = '#newsletter';
            retry.textContent = 'Try again';
            retry.onclick = event => {
                event.preventDefault();
                history.replaceState(history.state, '', '#newsletter');
                location.reload();
            };
            status.append(retry);
            status.scrollIntoView({ block: 'nearest' });
        } finally {
            clearTimeout(timer);
            link.style.removeProperty('cursor');
            link.removeAttribute('aria-busy');
            busy = false;
        }
    }

    link.addEventListener('click', event => {
        if (event.defaultPrevented || event.button || event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;
        event.preventDefault();
        openNewsletter();
    });

    // The desktop app's /newsletter-subscribe/ link arrives here.
    if (location.hash === '#newsletter') {
        history.replaceState(history.state, '', location.pathname + location.search);
        link.scrollIntoView({ block: 'center', behavior: 'instant' });
        openNewsletter();
    }
})();
