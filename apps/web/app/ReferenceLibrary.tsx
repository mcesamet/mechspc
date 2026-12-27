import { useEffect, useState } from "react";
import { request, type Design } from "./design";
import elements from "./elements.json";

type Entry = {
  kind: "polymer" | "chemical" | "mixture";
  name: string;
  formula?: string;
  cas?: string;
  code?: string;
  source: string;
  molar_g_mol?: number;
  cid?: number;
  parts?: { name: string; cas: string; mass: number; mole: number }[];
};
type Page = { items: Entry[]; total: number; counts: Record<string, number> };
const kinds = ["polymer", "chemical", "mixture"];
function composition(formula: string) {
  const tokens = Array.from(formula.matchAll(/([A-Z][a-z]?)(\d*)/g));
  if (!formula || tokens.map((t) => t[0]).join("") !== formula) return [];
  const amounts = new Map<string, number>();
  for (const [, symbol, count] of tokens) {
    if (!Object.hasOwn(elements, symbol) || Number(count || 1) <= 0) return [];
    amounts.set(symbol, (amounts.get(symbol) ?? 0) + Number(count || 1));
  }
  const parts = Array.from(amounts, ([name, count]) => ({
    name,
    count,
    molar_g_mol: elements[name as keyof typeof elements],
  }));
  const total = parts.reduce((s, p) => s + p.count * p.molar_g_mol, 0);
  return parts.map(({ name, count, molar_g_mol }) => ({
    name,
    molar_g_mol,
    mass_pct: (100 * count * molar_g_mol) / total,
  }));
}

export function ReferenceLibrary({
  design,
  apply,
}: {
  design: Design;
  apply: (d: Design, message: string) => void;
}) {
  const [kind, choose] = useState("polymer"),
    [query, search] = useState(""),
    [offset, page] = useState(0);
  const [data, show] = useState<Page>(),
    [stock, select] = useState<Entry>(),
    [error, warn] = useState(""),
    [busy, lock] = useState(false);
  useEffect(() => {
    const c = new AbortController();
    const timer = setTimeout(
      () =>
        request(
          "identities?" +
            new URLSearchParams({ kind, q: query, offset: String(offset) }),
          undefined,
          c.signal,
        )
          .then((value) => {
            if (!c.signal.aborted) show(value);
          })
          .catch(() => {
            if (!c.signal.aborted) warn("Reference library unavailable");
          }),
      180,
    );
    return () => {
      clearTimeout(timer);
      c.abort();
    };
  }, [kind, query, offset]);
  function reset(start = 0) {
    warn("");
    show(undefined);
    page(start);
    select(undefined);
  }
  const parts = composition(stock?.formula || "");
  if (stock)
    return (
      <form
        onSubmit={async (e) => {
          e.preventDefault();
          const f = new FormData(e.currentTarget);
          const name = String(f.get("name")).trim();
          const source = [
            stock.name,
            stock.code || stock.cas || stock.source,
            stock.formula,
            stock.kind === "polymer" ? "mechspc family" : "chemicals 1.5.2",
            String(f.get("evidence")).trim(),
          ]
            .filter(Boolean)
            .join(" · ");
          if (source.length > 300)
            return warn(
              "Combined reference exceeds 300 characters. Use a shorter citation or manual entry.",
            );
          const next = {
            ...design,
            selected: design.stocks.length,
            stocks: [
              ...design.stocks,
              {
                name,
                identity: stock.kind === "mixture" ? undefined : {
                  kind:stock.kind, key:(stock.code ?? stock.cas)!, formula:stock.formula ?? null,
                },
                source,
                density_g_cm3: Number(f.get("density")),
                cte_um_mk: null,
                price_usd: null,
                composition: f.has("ideal") ? parts : [],
              },
            ],
          };
          lock(true);
          try {
            await request("compare", next);
            apply(next, "Loaded " + name);
          } catch (e) {
            warn(String(e));
          } finally {
            lock(false);
          }
        }}
      >
        <h3>{stock.name}</h3>
        <p>
          Supply a grade-specific density. Price and expansion remain unknown
          until you edit the stock.
        </p>
        <label>
          Stock name
          <input
            name="name"
            defaultValue={(stock.code || stock.name).slice(0, 80)}
            required
            maxLength={80}
          />
        </label>
        <label>
          Measured density (g/cm³)
          <input
            name="density"
            type="number"
            step="any"
            min={0.000001}
            required
          />
        </label>
        <label>
          Density source
          <input name="evidence" required pattern=".*\S.*" maxLength={120} />
        </label>
        {parts.length > 0 && (
          <label className="trace-toggle">
            <input type="checkbox" name="ideal" />
            Use ideal {stock.kind === "polymer"
              ? "repeat unit"
              : "formula"}{" "}
            {stock.formula} for elemental composition. Excludes additives.
          </label>
        )}
        {error && <p role="alert">{error}</p>}
        <button type="submit" disabled={busy}>
          Add reference stock
        </button>
        <button
          type="button"
          disabled={busy}
          onClick={() => {
            select(undefined);
            warn("");
          }}
        >
          Back to results
        </button>
      </form>
    );
  return (
    <section className="material-tools">
      <p>
        Reference identities · No assumed density, thermal rating or supplier
        qualification. Polymer formulas describe ideal repeat units.
      </p>
      <div className="stock-buttons">
        {kinds.map((k) => (
          <button
            key={k}
            aria-pressed={kind === k}
            disabled={kind === k}
            onClick={() => {
              choose(k);
              search("");
              reset();
            }}
          >
            {k === "polymer"
              ? "Polymers"
              : k === "chemical"
                ? "Chemicals"
                : "Mixtures"}{" "}
            {data?.counts[k]}
          </button>
        ))}
      </div>
      <label>
        Search references
        <input
          type="search"
          placeholder="Name, abbreviation, formula or CAS"
          maxLength={100}
          value={query}
          onChange={(e) => {
            search(e.target.value);
            reset();
          }}
        />
      </label>
      {error ? (
        <p role="alert">{error}</p>
      ) : !data ? (
        <p>Searching…</p>
      ) : (
        <>
          <small>
            {data.total} matches · Page {1 + offset / 8}
          </small>
          {data.items.map((item, i) => (
            <article className="stock-result" key={i}>
              <strong>
                {item.code && item.code + " · "}
                {item.name}
              </strong>
              <p>
                {[
                  item.cas,
                  item.formula,
                  item.molar_g_mol && item.molar_g_mol + " g/mol",
                ]
                  .filter(Boolean)
                  .join(" · ")}
              </p>
              {item.parts?.map((p) => (
                <p key={p.cas}>
                  {p.name} ({p.cas}) · {(100 * p.mass).toFixed(3)}% mass ·{" "}
                  {(100 * p.mole).toFixed(3)}% mole
                </p>
              ))}
              <small>
                {item.kind !== "polymer" && "chemicals 1.5.2 · "}
                {item.source}
                {item.cid && " · PubChem CID " + item.cid}
              </small>
              {item.kind === "chemical" && (item.cas?.length ?? 0) > 12 ?
                <p>Database placeholder · no standard CAS link</p> : <button
                disabled={design.stocks.length >= 30 || item.name.length > 240}
                onClick={() => select(item)}
              >
                Use identity
              </button>}
            </article>
          ))}
          <div className="stock-buttons">
            <button disabled={!offset} onClick={() => reset(offset - 8)}>
              Previous page
            </button>
            <button
              disabled={offset + 8 >= data.total}
              onClick={() => reset(offset + 8)}
            >
              Next page
            </button>
          </div>
        </>
      )}
    </section>
  );
}
