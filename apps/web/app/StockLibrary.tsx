import { ReferenceLibrary } from "./ReferenceLibrary";
import { useState, useEffect, useRef } from "react";
import { Archive, History, Search } from "lucide-react";
import { Stock, Design, request } from "./design";

type Entry = {
  created: string;
  status: string;
  stock: Stock & { library_origin: { id: string; version: number } };
};
type Results = { items: Entry[]; more: boolean };
const size = 8;

function Summary({ entry }: { entry: Entry }) {
  const s = entry.stock;
  return (
    <>
      <div className="stock-title">
        <strong>{s.name}</strong>
        <small>
          v{s.library_origin.version} · {entry.status} at save
        </small>
      </div>
      <p>
        {s.density_g_cm3} g/cm³ ·{" "}
        {s.curve
          ? "CTE curve · " + s.curve.points.length + " points"
          : s.cte_um_mk == null
            ? "CTE unknown"
            : s.cte_um_mk + " µm/(m·K)"}{" "}
        · {s.price_usd == null ? "Unpriced" : "$" + s.price_usd}
      </p>
      {s.pack && <p>Pack · {s.pack.bar_length_mm} mm long · minimum {s.pack.minimum_packs} · shipping ${s.pack.shipping_usd}</p>}
      {s.provenance && (
        <p>
          {[
            s.provenance.grade,
            s.provenance.condition,
            s.provenance.supplier,
            s.provenance.lot,
            ...s.provenance.processes?.map(step => step.operation) ?? [],
            ...s.provenance.certificates?.map(c => c.number) ?? [],
            s.provenance.quote_date,
            s.provenance.quote_valid_until &&
              "valid through " + s.provenance.quote_valid_until,
          ]
            .filter(Boolean)
            .join(" · ")}
        </p>
      )}
      <small>
        {s.source || "No source supplied"} · Saved{" "}
        {new Date(entry.created).toLocaleDateString()}
      </small>
    </>
  );
}

export function StockLibrary({
  design,
  apply,
}: {
  design: Design;
  apply: (d: Design, message: string) => void;
}) {
  const [references, setReferences] = useState(false);
  const selected = design.stocks[design.selected];
  const [query, search] = useState("");
  const [status, filter] = useState("");
  const [price, setPrice] = useState("");
  const [priced, onlyPriced] = useState(false);
  const [history, browse] = useState<Entry>();
  const [offset, page] = useState(0);
  const [retry, refresh] = useState(0);
  const [results, show] = useState<Results>();
  const [error, warn] = useState("");
  const [busy, lock] = useState(false);
  const [conflict, confirmSave] = useState<Entry>();
  const [replace, confirmUse] = useState<Entry>();
  const active = useRef<AbortController | null>(null);
  useEffect(() => () => active.current?.abort(), []);
  const params = new URLSearchParams({
    offset: String(offset),
    limit: String(size),
  });
  if (history) params.set("history", history.stock.library_origin.id);
  else {
    if (query.trim()) params.set("q", query.trim());
    if (status) params.set("status", status);
    if (price) params.set("max_price", price);
    if (priced) params.set("priced", "true");
  }
  const path = "materials?" + params.toString();
  useEffect(() => {
    const ctrl = new AbortController();
    warn("");
    show(undefined);
    confirmUse(undefined);
    const timer = setTimeout(async () => {
      try {
        const result = await request(path, undefined, ctrl.signal);
        if (!ctrl.signal.aborted) show(result);
      } catch (e) {
        if (!ctrl.signal.aborted) warn(String(e));
      }
    }, 170);
    return () => {
      ctrl.abort();
      clearTimeout(timer);
    };
  }, [path, retry]);

  function reset() {
    page(0);
    confirmUse(undefined);
  }
  async function save() {
    const ctrl = new AbortController();
    active.current = ctrl;
    lock(true);
    warn("");
    try {
      const res = await fetch("/api/materials", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        signal: ctrl.signal,
        body: JSON.stringify({
          stock: selected,
          expected_version: conflict?.stock.library_origin.version ?? 0,
        }),
      });
      const body = await res.json();
      if (ctrl.signal.aborted) return;
      if (res.status === 409 && body.detail?.latest) {
        confirmSave(body.detail.latest);
        return;
      }
      if (!res.ok)
        throw Error(
          "Could not save this record. Check the stock fields and try again.",
        );
      const entry: Entry = body;
      apply(
        {
          ...design,
          stocks: design.stocks.map((s, i) =>
            i === design.selected ? entry.stock : s,
          ),
        },
        "Saved to library · " +
          selected.name +
          " v" +
          entry.stock.library_origin.version,
      );
    } catch (e) {
      if (!ctrl.signal.aborted) warn(String(e));
    } finally {
      lock(false);
    }
  }

  async function useEntry(entry: Entry, index: number) {
    if (index >= 0 && replace !== entry) {
      confirmUse(entry);
      return;
    }
    const next = {
      ...design,
      selected: index < 0 ? design.stocks.length : index,
      stocks:
        index < 0
          ? [...design.stocks, entry.stock]
          : design.stocks.map((s, i) => (i === index ? entry.stock : s)),
    };
    const ctrl = new AbortController();
    active.current = ctrl;
    lock(true);
    warn("");
    try {
      await request("compare", next, ctrl.signal);
      if (!ctrl.signal.aborted)
        apply(
          next,
          "Loaded " +
            entry.stock.name +
            " v" +
            entry.stock.library_origin.version,
        );
    } catch (e) {
      if (!ctrl.signal.aborted) warn(String(e));
    } finally {
      lock(false);
    }
  }

  return references ? (
    <div className="material-tools stock-library">
      <button onClick={() => setReferences(false)}>Saved materials</button>
      <ReferenceLibrary design={design} apply={apply} />
    </div>
  ) : (
    <div className="material-tools stock-library">
      <button disabled={busy} onClick={() => setReferences(true)}>
        Browse chemical references
      </button>
      {!history && (
        <section className="trace-record">
          <small>Selected in this design</small>
          <h3>
            {selected.name}
            {selected.library_origin &&
              " · based on v" + selected.library_origin.version}
          </h3>
          {conflict ? (
            <>
              <p>
                This name already has different saved data. Latest library
                version
              </p>
              <Summary entry={conflict} />
              <p>
                Saving the selected stock creates a new version. Previous
                versions stay available.
              </p>
            </>
          ) : (
            <p>
              Save a copy with its evidence and pricing. Everyone on this
              installation can access it.
            </p>
          )}
          <div className="stock-buttons">
            <button className="primary" disabled={busy} onClick={save}>
              <Archive />
              {conflict
                ? "Save as v" + (conflict.stock.library_origin.version + 1)
                : "Save to library"}
            </button>
            {conflict && (
              <button disabled={busy} onClick={() => confirmSave(undefined)}>
                Cancel
              </button>
            )}
          </div>
        </section>
      )}
      {history ? (
        <>
          <button
            onClick={() => {
              browse(undefined);
              reset();
            }}
          >
            Back to search
          </button>
          <h3>Version history · {history.stock.name}</h3>
        </>
      ) : (
        <>
          <label className="search">
            <Search />
            <input
              aria-label="Search saved materials"
              type="search"
              maxLength={160}
              placeholder="Name, grade, supplier, lot or element"
              value={query}
              onChange={(e) => {
                search(e.target.value);
                reset();
              }}
            />
          </label>
          <div className="stock-filters">
            <label>
              Review
              <select
                value={status}
                onChange={(e) => {
                  filter(e.target.value);
                  reset();
                }}
              >
                <option value="">All reviews</option>
                {["accepted", "unreviewed", "stale", "disputed"].map((s) => (
                  <option key={s} value={s}>
                    {s}
                  </option>
                ))}
              </select>
            </label>
            <label>
              Max stock price ($)
              <input
                type="number"
                min={0}
                max={1e7}
                step="any"
                value={price}
                placeholder="Any"
                onChange={(e) => {
                  setPrice(e.target.value);
                  reset();
                }}
              />
            </label>
          </div>
          <label className="choice">
            <input
              type="checkbox"
              checked={priced}
              onChange={(e) => {
                onlyPriced(e.target.checked);
                reset();
              }}
            />
            Only priced materials
          </label>
        </>
      )}
      {error && (
        <p role="alert">
          {error} <button onClick={() => refresh(retry + 1)}>Retry</button>
        </p>
      )}
      {!results && !error && <p>Searching library…</p>}
      {results && !results.items.length && (
        <p>
          {query || status || price || priced
            ? "No matching materials. Try fewer filters."
            : "No saved materials yet. Save the selected stock to start your library."}
        </p>
      )}
      {results?.items.map((entry) => {
        const s = entry.stock;
        const index = design.stocks.findIndex(
          (item) => item.name.toLowerCase() === s.name.toLowerCase(),
        );
        const full = index < 0 && design.stocks.length >= 30;
        return (
          <section className="stock-result" key={s.library_origin.id}>
            <Summary entry={entry} />
            {replace === entry && (
              <p>
                Replace {design.stocks[index].name} in the draft? Its unsaved
                edits will be lost. Saved designs stay unchanged.
              </p>
            )}
            <div className="stock-buttons">
              <button
                disabled={busy || full}
                onClick={() => useEntry(entry, index)}
              >
                {full
                  ? "Comparison full"
                  : index < 0
                    ? "Add to design"
                    : replace === entry
                      ? "Confirm replacement"
                      : "Replace in draft"}
              </button>
              {replace === entry && (
                <button onClick={() => confirmUse(undefined)}>Cancel</button>
              )}
              {!history && (
                <button
                  disabled={busy}
                  onClick={() => {
                    reset();
                    browse(entry);
                    confirmSave(undefined);
                  }}
                >
                  <History />
                  Versions
                </button>
              )}
            </div>
          </section>
        );
      })}
      {(offset > 0 || results?.more) && (
        <div className="stock-buttons">
          <button disabled={offset === 0} onClick={() => page(offset - size)}>
            Previous
          </button>
          <span>Page {offset / size + 1}</span>
          <button disabled={!results?.more} onClick={() => page(offset + size)}>
            Next
          </button>
        </div>
      )}
    </div>
  );
}
