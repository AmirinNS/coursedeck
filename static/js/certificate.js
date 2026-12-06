const printButton = document.querySelector("[data-print-certificate]");
const copyButton = document.querySelector("[data-copy-certificate]");
const status = document.querySelector("[data-copy-status]");

printButton.addEventListener("click", () => window.print());

copyButton.addEventListener("click", async () => {
    try {
        await navigator.clipboard.writeText(window.location.href);
        status.textContent = "Certificate link copied.";
    } catch {
        status.textContent = "Copy the public URL printed on the certificate.";
        window.getSelection().selectAllChildren(document.querySelector(".cert-url"));
    }
});
