export function wordChanges(before, after) {
  const split = text => text.match(/\s+|[^\s]+\s*/gu) || [];
  const left = split(before), right = split(after);
  if (!left.length || !right.length || left.length * right.length > 40000) return null;
  const equal = (a, b) => left[a].trim() === right[b].trim();
  const lengths = Array.from({length:left.length+1}, () => new Uint16Array(right.length+1));
  for (let a = left.length-1; a >= 0; a--) for (let b = right.length-1; b >= 0; b--) {
    lengths[a][b] = equal(a,b) ? lengths[a+1][b+1]+1 : Math.max(lengths[a+1][b], lengths[a][b+1]);
  }
  const parts = tokens => tokens.map(text => ({text, different:true}));
  const old = parts(left), incoming = parts(right);
  let a = 0, b = 0;
  while (a < left.length && b < right.length) {
    if (equal(a,b)) { old[a++].different = false; incoming[b++].different = false; }
    else if (lengths[a+1][b] >= lengths[a][b+1]) a++;
    else b++;
  }
  return {old, incoming};
}
