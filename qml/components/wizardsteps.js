.pragma library

// The setup assistant as data. A channel adds its own page by inserting a line.
// condition (optional): function returning false to leave the step out.
var steps = [
    { id: "welcome",  page: "WelcomeStep.qml" },
    { id: "service",  page: "ServiceStep.qml" },
    { id: "code",     page: "CodeStep.qml" },
    { id: "commands", page: "CommandsStep.qml" },
    { id: "security", page: "SecurityStep.qml" },
    { id: "internet", page: "InternetStep.qml" },
    { id: "test",     page: "TestStep.qml" },
    { id: "card",     page: "CardStep.qml" }
];

function active() {
    return steps.filter(function (s) { return !s.condition || s.condition(); });
}

function count() { return active().length; }

// 1-based
function position(id) {
    var list = active();
    for (var i = 0; i < list.length; i++)
        if (list[i].id === id) return i + 1;
    return 0;
}

function next(id) { return active()[position(id)] || null; }
