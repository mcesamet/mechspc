import { useState, useEffect } from "react";
import { request, Stock, Row } from "./design";
import { Plus, Search } from "lucide-react";

export function Library({
  names,
  add,
}: {
  names: string[];
  add: (item: Stock, asWindow: boolean) => void;
}) {
  const [query, search] = useState("");
  const [items, set] = useState<Stock[]>([]);
  const [problem, warn] = useState(false);
  const [windowMode, mode] = useState(false);
  useEffect(() => {
    request("catalog")
      .then(set)
      .catch(() => warn(true));
  }, []);
  const filtered = items.filter((s) =>
    (s.optics!.vendor + " " + s.name)
      .toLowerCase()
      .replace(/[^a-z0-9]/g, "")
      .includes(query.toLowerCase().replace(/[^a-z0-9]/g, "")),
  );
  return (
    <>
      <p>
        Optical glass · Mean expansion from −30 to 70 °C. Check each grade
        against its batch certificate. Add a local stock price under material
        evidence.
      </p>
      <label className="search">
        <Search />
        <input
          type="search"
          aria-label="Search glass"
          placeholder="Search grade or maker"
          value={query}
          onChange={(e) => search(e.target.value)}
        />
      </label>
      <label className="choice">
        <input
          type="checkbox"
          checked={windowMode}
          onChange={(e) => mode(e.target.checked)}
        />
        Switch to a 2 mm solid window at the current diameter
      </label>
      {problem ? (
        <p role="alert">Catalog unavailable. Reopen to retry.</p>
      ) : !items.length ? (
        <p>Loading grades…</p>
      ) : !filtered.length ? (
        <p>No matching grades.</p>
      ) : (
        filtered.map((item) => {
          const exists = names.includes(item.name.toLowerCase());
          return (
            <div key={item.name} className="grade">
              <div>
                <b>{item.name}</b> <small>{item.optics!.vendor}</small>
                <small>
                  {item.density_g_cm3} g/cm³ · {item.cte_um_mk} µm/(m·K) · nᵈ{" "}
                  {item.optics!.n_d}
                </small>
              </div>
              <button
                aria-label={"Add " + item.name}
                disabled={exists}
                onClick={() => add(item, windowMode)}
              >
                {exists ? "Added" : <Plus />}
              </button>
            </div>
          );
        })
      )}
      <p>
        Source · opticalglass 2.0.3, SCHOTT and OHARA tables. OHARA densities
        are approximate conversions from specific gravity.
      </p>
    </>
  );
}

export function Spectrum({ stock, row }: { stock: Stock; row?: Row }) {
  const optics = row?.optical;
  return (
    <section className="panel spectrum">
      <h2>Window optics · {stock.name}</h2>
      {!optics ? (
        <p>
          {row
            ? "Select a grade from the glass library to calculate spectral focus shift."
            : "Awaiting valid inputs…"}
        </p>
      ) : (
        <>
          <div className="spectral">
            <div>
              {optics.shifts_um.map((value, i) => (
                <div className="wave" key={i}>
                  <span>{["F · 486.1", "d · 587.6", "C · 656.3"][i]} nm</span>
                  <div className="track">
                    <div
                      style={{
                        width:
                          (value / Math.max(...optics.shifts_um)) * 100 + "%",
                        background: ["#397eec", "#d39519", "#d34e48"][i],
                      }}
                    />
                  </div>
                  <b>{value.toFixed(2)} µm</b>
                </div>
              ))}
            </div>
            <div>
              <small>F–C spread</small>
              <strong>{optics.spread_um.toFixed(2)} µm</strong>
            </div>
            <div>
              <small>Reflection per face · d</small>
              <strong>{optics.reflectance_pct.toFixed(2)}%</strong>
            </div>
            <div>
              <small>Abbe number</small>
              <strong>{optics.abbe.toFixed(2)}</strong>
            </div>
          </div>
          <small>
            Paraxial focus shift in air at nominal thickness and catalog
            indices. Uncoated faces at normal incidence. Temperature affects
            mechanical drift only.
          </small>
        </>
      )}
    </section>
  );
}
