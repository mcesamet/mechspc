// Reject ambiguous field names including equivalent escaped forms. The callers
// also cap the byte length of each project, stream frame and measurement.
/** @param {string} text */
export function strictJson(text, kind = "measurement") {
  const data = JSON.parse(text, (_key, value) => {
    if (typeof value === "number" && !Number.isFinite(value)) throw Error("Invalid " + kind + " number");
    return value;
  });
  const stack = [];
  for (const [token] of text.matchAll(/"(?:[^"\\]|\\.)*"\s*:?|[{}[\]]/g)) {
    if (token === "{" || token === "[") {
      if (stack.length >= 64) throw Error("JSON nesting is too deep");
      stack.push(new Set());
    } else if (token === "}" || token === "]") stack.pop();
    else if (token.endsWith(":")) {
      const key = JSON.parse(token.slice(0, -1));
      const seen = stack.at(-1);
      if (seen.has(key)) throw Error("Duplicate " + kind + " field");
      seen.add(key);
    }
  }
  return data;
}
