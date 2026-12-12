export default function ({ parentElement, data, setStateValue }) {
    const box = parentElement.querySelector(".verification-widget");
    if (box.dataset.challenge === data.nonce) return;
    box.dataset.challenge = data.nonce;

    function render() {
        if (!box.isConnected || box.dataset.challenge !== data.nonce) return;
        window.turnstile.render(box, {
            sitekey: data.sitekey,
            action: "supervisor_login",
            cData: data.nonce,
            size: "flexible",
            callback: token => setStateValue("token", token),
            "expired-callback": () => setStateValue("token", ""),
            "error-callback": () => setStateValue("token", "")
        });
    }

    if (window.turnstile) {
        render();
        return;
    }
    const script = document.createElement("script");
    script.src = "https://challenges.cloudflare.com/turnstile/v0/api.js?render=explicit";
    script.onload = render;
    script.onerror = () => {
        box.textContent = "Verification unavailable. Check your connection and retry.";
    };
    document.head.appendChild(script);
}
