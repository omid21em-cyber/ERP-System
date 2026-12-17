document.addEventListener("DOMContentLoaded", () => {
    // Collapsible Sidebar
    const toggleBtn = document.getElementById("sidebarToggle");
    const sidebar = document.getElementById("erpSidebar");
    if (toggleBtn && sidebar) {
        toggleBtn.addEventListener("click", () => {
            sidebar.classList.toggle("collapsed");
        });
    }

    // Session Activity Ping & Max Duration Warning (Part 11.30 & 11.31)
    const csrfMeta = document.querySelector('meta[name="csrf-token"]');
    if (!csrfMeta) return;
    const csrfToken = csrfMeta.getAttribute("content");

    let userInteracted = false;
    ["click", "keydown", "scroll"].forEach(evt => {
        document.addEventListener(evt, () => { userInteracted = true; }, { passive: true });
    });

    const warningModal = document.getElementById("sessionWarningModal");
    const extendBtn = document.getElementById("extendSessionBtn");
    const sessionBadge = document.getElementById("sessionBadge");

    async function pingSession() {
        if (!userInteracted) return;
        userInteracted = false;
        try {
            const res = await fetch("/session/ping", {
                method: "POST",
                headers: { "X-CSRFToken": csrfToken }
            });
            if (res.status === 401) {
                window.location.href = "/auth/login";
                return;
            }
            const data = await res.json();
            if (data.valid && sessionBadge) {
                const mins = Math.ceil(data.remaining_max_seconds / 60);
                sessionBadge.textContent = `اعتبار نشست: ${mins} دقیقه`;
                if (data.remaining_max_seconds <= 300 && data.can_extend && warningModal) {
                    warningModal.classList.remove("hidden");
                }
            }
        } catch (e) {
            console.error("Session ping error", e);
        }
    }

    // Send genuine user activity heartbeat every 60 seconds
    setInterval(pingSession, 60000);

    if (extendBtn) {
        extendBtn.addEventListener("click", async () => {
            const res = await fetch("/session/extend", {
                method: "POST",
                headers: { "X-CSRFToken": csrfToken }
            });
            const data = await res.json();
            if (data.success && warningModal) {
                warningModal.classList.add("hidden");
                const mins = Math.ceil(data.remaining_max_seconds / 60);
                if (sessionBadge) sessionBadge.textContent = `اعتبار نشست: ${mins} دقیقه`;
            }
        });
    }
});
