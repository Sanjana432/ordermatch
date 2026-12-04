const el = id => document.getElementById(id);
const status = el("status");
const scenario = el("scenario");
const slider = el("scrub");
const play = el("play");
const number = value => Number(value).toLocaleString();
const format = value => typeof value === "number" ? number(value) : "—";
let current = null;
let step = 0;
let timer = null;
let request = 0;

function node(tag, text = "", className) {
  const item = document.createElement(tag);
  item.textContent = text;
  if (className) item.className = className;
  return item;
}

function setStatus(text, error = false) {
  status.textContent = text;
  status.dataset.error = String(error);
}

function describe(command) {
  if (!command) return "No events yet";
  if (command.type === "cancel") return "Cancel " + (command.id || "order");
  if (command.type === "limit") {
    const side = command.side === "buy" ? "Buy" : command.side === "sell" ? "Sell" : "Limit";
    return side + " " + format(command.quantity) + " @ " + format(command.price) + (command.id ? " · " + command.id : "");
  }
  return "Unknown command";
}

function outcomeText(outcome) {
  if (outcome.reason) return outcome.reason;
  if (outcome.status === "rested") return number(outcome.remaining) + " units joined the queue.";
  if (outcome.status === "cancelled") return number(outcome.cancelled_quantity) + " units removed.";
  if (outcome.status === "partially_filled") return number(outcome.remaining) + " units remained in the book.";
  return "Fully filled.";
}

function loadLevels(id, levels, largest) {
  const rows = levels.map(level => {
    const bar = node("article", "", "level");
    bar.style.setProperty("--load", (level.quantity / largest * 100) + "%");
    const price = node("p");
    price.append(node("strong", number(level.price)), node("b", number(level.quantity) + " units"));
    const queue = node("span", level.orders.map(order => order.id + " (" + number(order.quantity) + ")").join(" → "));
    bar.append(price, queue);
    return bar;
  });
  el(id).replaceChildren(...(rows.length ? rows : [node("p", "No open orders", "empty")]));
}

function loadTape() {
  const records = [];
  for (let i = step; i > 0; i--) {
    const frame = current.frames[i];
    const row = node("li", "Event " + i + " · " + describe(frame.command));
    row.dataset.current = String(i === step);
    row.dataset.rejected = String(frame.outcome.status === "rejected");
    row.append(node("span", outcomeText(frame.outcome), "event-meta"));
    records.push(row);
    for (const trade of frame.outcome.trades) {
      const fill = node("li", "Trade " + trade.trade + " · " + number(trade.quantity) + " @ " + number(trade.price));
      fill.dataset.trade = "true";
      fill.append(node("span", "Resting " + trade.maker + " · Incoming " + trade.taker, "event-meta"));
      records.push(fill);
    }
  }
  el("tape").replaceChildren(...(records.length ? records : [node("li", "Advance the replay to see outcomes.")]));
  el("tape").scrollTop = 0;
}

function render() {
  const frame = current.frames[step];
  const book = frame.book;
  el("counter").textContent = "Event " + step + " of " + current.events;
  slider.value = step;
  el("spread").textContent = book.spread === null ? "—" : number(book.spread) + " ticks";
  el("open").textContent = number(book.open_orders);
  el("traded").textContent = number(book.traded_quantity);
  el("event-detail").textContent = step ? describe(frame.command) : "The book starts empty.";
  const largest = Math.max(1, ...book.bids.map(level => level.quantity), ...book.asks.map(level => level.quantity));
  loadLevels("bids", book.bids, largest);
  loadLevels("asks", book.asks, largest);
  loadTape();
  el("before").disabled = step === 0;
  el("next").disabled = step >= current.events;
  play.disabled = !current.events;
}

function stop() {
  if (timer !== null) {
    clearInterval(timer);
    timer = null;
    play.textContent = "Play";
  }
}

function seek(next) {
  if (!current) return;
  step = Math.max(0, Math.min(current.events, next));
  if (step >= current.events) stop();
  render();
}

async function load(url, options, custom = false) {
  stop();
  const token = ++request;
  el("workspace").hidden = true;
  setStatus("Loading the replay…");
  try {
    const response = await fetch(url, options);
    const payload = await response.json();
    if (!response.ok) throw new Error(payload.error);
    if (token !== request) return;
    current = payload;
    if (!custom) el("commands").value = JSON.stringify(payload.commands, null, 2);
    el("description").textContent = custom ? "Custom event list. Step through each command to see what changes." : payload.description;
    slider.max = payload.events;
    slider.disabled = !payload.events;
    el("workspace").hidden = false;
    seek(payload.start || 0);
    setStatus(number(payload.events) + (payload.events === 1 ? " event ready." : " events ready."));
  } catch (error) {
    if (token === request) setStatus(error.message || "Could not load the replay.", true);
  }
}

el("reset").addEventListener("click", () => { stop(); seek(0); });
el("before").addEventListener("click", () => { stop(); seek(step - 1); });
el("next").addEventListener("click", () => { stop(); seek(step + 1); });
slider.addEventListener("input", () => { stop(); seek(slider.valueAsNumber); });
play.addEventListener("click", () => {
  if (timer !== null) { stop(); return; }
  if (step >= current.events) seek(0);
  play.textContent = "Pause";
  timer = setInterval(() => seek(step + 1), 750);
});
el("custom").addEventListener("submit", event => {
  event.preventDefault();
  try {
    const commands = JSON.parse(el("commands").value);
    load("/api/replay", {method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify({commands})}, true);
  } catch (error) {
    setStatus("Event list must be valid JSON.", true);
  }
});

function loadScenario() {
  load("/api/scenarios/" + scenario.value);
}
scenario.addEventListener("change", loadScenario);
loadScenario();
