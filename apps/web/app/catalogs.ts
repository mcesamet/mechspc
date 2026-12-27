export const freecad = [
  {
    "name": "Aluminum-6061-T6",
    "url": "https://raw.githubusercontent.com/FreeCAD/FreeCAD/baf5903fc0b51ecd338b17f820e86c2cd73f5faa/src/Mod/Material/Resources/Materials/Standard/Metal/Aluminum/Aluminum-6061-T6.FCMat",
    "hash": "23f382a406c6e7c1c7fe4bcb3ed1206dc1a8470106234296948c0b351ca5e264"
  },
  {
    "name": "Aluminum-7075-T6",
    "url": "https://raw.githubusercontent.com/FreeCAD/FreeCAD/baf5903fc0b51ecd338b17f820e86c2cd73f5faa/src/Mod/Material/Resources/Materials/Standard/Metal/Aluminum/Aluminum-7075-T6.FCMat",
    "hash": "faf0e835fa41c9656f7450eed6788ca735403ed3380fde7fff4dad2be35f3580"
  },
  {
    "name": "Copper-102",
    "url": "https://raw.githubusercontent.com/FreeCAD/FreeCAD/baf5903fc0b51ecd338b17f820e86c2cd73f5faa/src/Mod/Material/Resources/Materials/Standard/Metal/Copper/Copper-102.FCMat",
    "hash": "26955533ec355547761b23ede206d11dedb7ef43869521265f04779d56e076fb"
  },
  {
    "name": "PEEK-Generic",
    "url": "https://raw.githubusercontent.com/FreeCAD/FreeCAD/baf5903fc0b51ecd338b17f820e86c2cd73f5faa/src/Mod/Material/Resources/Materials/Standard/Thermoplast/PEEK-Generic.FCMat",
    "hash": "6c2e8aa219d3d8b9653bec91b1d406ab9dd9344643535e4a0f75556ccc48094c"
  },
  {
    "name": "PTFE-Generic",
    "url": "https://raw.githubusercontent.com/FreeCAD/FreeCAD/baf5903fc0b51ecd338b17f820e86c2cd73f5faa/src/Mod/Material/Resources/Materials/Standard/Thermoplast/PTFE-Generic.FCMat",
    "hash": "0686f0b63b21725a21c00cf38f7cf6297a66d5fc0d7dbe7fdf5049f47c0873f7"
  },
  {
    "name": "Ti-6Al-4V",
    "url": "https://raw.githubusercontent.com/FreeCAD/FreeCAD/baf5903fc0b51ecd338b17f820e86c2cd73f5faa/src/Mod/Material/Resources/Materials/Standard/Metal/Titanium/Ti-6Al-4V.FCMat",
    "hash": "f7d866fd359eba6d0eac38da63f0640851ba45a37cd7ed4f0294cfa60ca5e070"
  }
];
export const elements = ["Al","Si","Ti","Fe","Cu","W"];
const revision = "a4859536499c2cb7ddf2666d8273e4ec98084d0a";
export const periodic = {
  url: "https://raw.githubusercontent.com/Bowserinator/Periodic-Table-JSON/"+revision+"/PeriodicTableJSON.json",
  hash: "e34d5ea4c20c3fd5c51cef52360d1527e4fbdcaebc141f3b74f4dabd3d910638",
};

export async function verify(text:string, expected:string) {
  const bytes = new TextEncoder().encode(text);
  const result = new Uint8Array(await crypto.subtle.digest("SHA-256",bytes));
  const value = Array.from(result,x=>x.toString(16).padStart(2,"0")).join("");
  if (value !== expected) throw Error("Catalog checksum mismatch. No data imported.");
}

export function elementStock(text:string,symbol:string) {
  const entry = JSON.parse(text).elements.find((x:{symbol:string}) => x.symbol===symbol);
  if (entry?.phase !== "Solid" || entry.density_unit !== "g/cm3" || entry.density !== entry.density_g_cm3)
    throw Error("Unexpected element phase or density units.");
  const source = "Bowserinator/Periodic-Table-JSON · "+entry.name+" · CC BY-SA 3.0 · "+revision;
  const reading = {quantity:"density",value:entry.density,unit:"g/cm3",source,revision,
    method:"Element catalog",conditions:"Solid, reference temperature unspecified",license:"CC-BY-SA-3.0"};
  return JSON.stringify([{ name:entry.name+" ("+symbol+")",source,readings:[reading],
    density_g_cm3:entry.density,cte_um_mk:null,price_usd:null }],null,2);
}
