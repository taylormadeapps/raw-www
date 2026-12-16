'use strict';

// Harmonculus affiliate referrals, shared by the desktop page and the MPC page.
// An affiliate link carries ?ref=<code>. With the visitor's consent the code is
// kept for 90 days in a first-party cookie on ruminantaudioworks.com, so both
// sites see it, and every Moonbase buy link on the page carries it as
// utm_source. Moonbase matches that tag against the affiliate's contract.
// The latest consented link replaces an earlier one.
// The MPC page pins this file with an integrity hash: update it on every change.
(() => {
    const PARAMETER = 'ref';
    const COOKIE = 'raw_hm_ref';
    const LIFETIME_SECONDS = 90 * 24 * 60 * 60;
    const CODE = /^[A-Za-z0-9_-]{1,64}$/;
    const SHARED_DOMAIN = 'ruminantaudioworks.com';
    const BUY_LINKS = 'a[href^="https://ruminantaudioworks.moonbase.sh/buy/"]';
    const MEDIUM = 'affiliate';

    const consent = document.getElementById('referral-consent');

    function validCode(value) {
        const code = (value || '').trim();
        return CODE.test(code) ? code : null;
    }

    function cookieAttributes() {
        const host = location.hostname;
        const shared = host === SHARED_DOMAIN || host.endsWith(`.${SHARED_DOMAIN}`);
        return `; Path=/; SameSite=Lax${shared ? `; Domain=${SHARED_DOMAIN}` : ''}${location.protocol === 'https:' ? '; Secure' : ''}`;
    }

    function storedCode() {
        const value = document.cookie.split(/;\s*/)
            .find((cookie) => cookie.startsWith(`${COOKIE}=`))
            ?.slice(COOKIE.length + 1);
        return value === undefined ? null : validCode(decodeURIComponent(value));
    }

    function hasStoredCookie() {
        return document.cookie.split(/;\s*/).some((cookie) => cookie.startsWith(`${COOKIE}=`));
    }

    function storeCode(code) {
        document.cookie = `${COOKIE}=${encodeURIComponent(code)}; Max-Age=${LIFETIME_SECONDS}${cookieAttributes()}`;
        return storedCode() === code;
    }

    function tagBuyLinks(code) {
        for (const link of document.querySelectorAll(BUY_LINKS)) {
            const url = new URL(link.href);
            url.searchParams.set('utm_source', code);
            url.searchParams.set('utm_medium', MEDIUM);
            link.href = url.href;
        }
    }

    function removeParameterFromAddress() {
        const url = new URL(location.href);
        url.searchParams.delete(PARAMETER);
        history.replaceState(history.state, '', `${url.pathname}${url.search}${url.hash}`);
    }

    // The prompt sits at the top of the page; once answered, return the visitor
    // to the section their link pointed at, if any.
    function closeConsent() {
        consent.hidden = true;
        const target = location.hash ? document.getElementById(decodeURIComponent(location.hash.slice(1))) : null;
        if (target) target.scrollIntoView();
        document.getElementById('main')?.focus({ preventScroll: true });
    }

    const address = new URL(location.href);
    const hadParameter = address.searchParams.has(PARAMETER);
    const incoming = validCode(address.searchParams.get(PARAMETER));

    if (hadParameter && !incoming) {
        console.warn(`Ignored an affiliate code that is not 1-64 letters, digits, hyphens or underscores: ${address.searchParams.get(PARAMETER)}`);
        removeParameterFromAddress();
    }

    // A cookie that exists means the visitor already allowed referral tracking,
    // so a new link replaces the stored code without asking again.
    if (!incoming || hasStoredCookie()) {
        if (incoming) {
            if (!storeCode(incoming)) console.error(`The affiliate code ${incoming} could not replace the stored one.`);
            removeParameterFromAddress();
        }
        const code = storedCode();
        if (code) tagBuyLinks(code);
        return;
    }

    if (!consent) {
        console.error('This page has no referral consent prompt, so the affiliate code was not used.');
        removeParameterFromAddress();
        return;
    }

    const status = consent.querySelector('[data-referral-status]');
    const allow = consent.querySelector('[data-referral-allow]');
    const decline = consent.querySelector('[data-referral-decline]');

    allow.addEventListener('click', () => {
        if (!storeCode(incoming)) {
            status.textContent = consent.dataset.errorText;
            console.error('This browser refused the affiliate cookie.');
            return;
        }
        tagBuyLinks(incoming);
        removeParameterFromAddress();
        closeConsent();
    });

    decline.addEventListener('click', () => {
        removeParameterFromAddress();
        closeConsent();
    });

    consent.hidden = false;
    // A link such as ?ref=name#download would otherwise scroll past the prompt.
    // The browser scrolls to the fragment as the page loads, so bring the
    // prompt into view after that.
    if (location.hash) {
        const showPrompt = () => requestAnimationFrame(() => consent.scrollIntoView({ block: 'start' }));
        if (document.readyState === 'complete') showPrompt();
        else addEventListener('load', showPrompt, { once: true });
    }
})();
