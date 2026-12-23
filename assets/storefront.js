// A dynamic import gives the newsletter and regional banner a single setup,
// whichever opens first. RAW maintains this module for all three sites.
export const storefront = loadWidget();

function loadWidget() {
    // Moonbase reads mb_* commands on setup. Ignore these on product and signup pages.
    // Keep the site's own language, referral and fragment.
    const url = new URL(location.href);
    const commands = [...url.searchParams.keys()].filter(key => key.startsWith('mb_'));
    if (commands.length) {
        for (const key of commands) url.searchParams.delete(key);
        history.replaceState(history.state, '', url);
    }
    return new Promise((resolve, reject) => {
        const script = document.createElement('script');
        script.src = 'https://assets.moonbase.sh/storefront/moonbase.js';
        script.referrerPolicy = 'no-referrer';
        script.onload = resolve;
        script.onerror = () => reject(new Error('Moonbase storefront unavailable'));
        document.head.append(script);
    }).then(() => window.Moonbase.setup('https://ruminantaudioworks.moonbase.sh', {
        toolbar: { enabled: false },
        promotions: { enabled: false },
        attribution: { consent: false },
        communicationPreferences: { show: { newsletter: true, productUpdates: false } },
        theme: { dark: true, colors: { primary: '#f0c96a' }, fonts: { heading: 'system', body: 'system' } }
    })).then(() => window.Moonbase);
}
