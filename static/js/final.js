const form = document.querySelector("[data-final-form]");
const questions = [...form.querySelectorAll("fieldset")];
const count = form.querySelector("[data-final-count]");
const feedback = form.querySelector("[data-final-feedback]");

function unansweredQuestions() {
    return questions.filter((question) => !question.querySelector("input:checked"));
}

function updateCount() {
    const answered = questions.length - unansweredQuestions().length;
    count.textContent = `${answered} of ${questions.length} answered`;
    if (answered === questions.length) feedback.hidden = true;
}

form.addEventListener("change", updateCount);
form.addEventListener("submit", (event) => {
    const [first] = unansweredQuestions();
    if (first) {
        event.preventDefault();
        feedback.hidden = false;
        first.querySelector("input").focus();
    }
});
form.noValidate = true;
updateCount();
