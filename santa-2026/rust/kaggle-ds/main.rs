// elf_lns: large-neighbourhood search for Kaggle Santa 2026 (The Elf Calculator).
// Program = straight-line program (SSA DAG of values). Move: remove a connected set D of k
// instructions, re-synthesise every value the rest of the program still needs (plus targets
// produced only inside D) in <= k-1 steps from the live pool, by greedy direct production
// plus meet-in-the-middle over one-step forward values (F1) and backward inverses of targets.
// Every accepted program is re-checked by an exact simulator with validate.py semantics.
use std::collections::HashSet;
use std::io::Write;
use std::sync::atomic::{AtomicUsize, Ordering};
use std::sync::{Arc, Mutex};
use std::time::{Duration, Instant};

const NREG: usize = 48;
const OPS: [char; 4] = ['+', '-', '*', '/'];

// ---------------- fast open-addressing set u64 -> u32 (key 0 = empty; values are >= 1) ------
struct VMap {
    keys: Vec<u64>,
    vals: Vec<u32>,
    bits: u32,
    mask: usize,
    list: Vec<u64>,
}
impl VMap {
    fn new(n: usize) -> VMap {
        let mut bits = 4;
        while (1usize << bits) < n * 2 + 8 {
            bits += 1;
        }
        VMap { keys: vec![0; 1 << bits], vals: vec![0; 1 << bits], bits, mask: (1 << bits) - 1, list: Vec::new() }
    }
    #[inline]
    fn slot(&self, k: u64) -> usize {
        (k.wrapping_mul(0x9E3779B97F4A7C15) >> (64 - self.bits)) as usize
    }
    fn clear(&mut self) {
        if self.list.len() * 4 > self.keys.len() {
            self.keys.iter_mut().for_each(|k| *k = 0);
        } else {
            let mut slots = Vec::with_capacity(self.list.len());
            for &k in &self.list {
                let mut s = self.slot(k);
                while self.keys[s] != k {
                    s = (s + 1) & self.mask;
                }
                slots.push(s);
            }
            for s in slots {
                self.keys[s] = 0;
            }
        }
        self.list.clear();
    }
    #[inline]
    fn insert(&mut self, k: u64, v: u32) {
        let mut s = self.slot(k);
        loop {
            let kk = self.keys[s];
            if kk == 0 {
                self.keys[s] = k;
                self.vals[s] = v;
                self.list.push(k);
                return;
            }
            if kk == k {
                return;
            }
            s = (s + 1) & self.mask;
        }
    }
    #[inline]
    fn get(&self, k: u64) -> Option<u32> {
        let mut s = self.slot(k);
        loop {
            let kk = self.keys[s];
            if kk == k {
                return Some(self.vals[s]);
            }
            if kk == 0 {
                return None;
            }
            s = (s + 1) & self.mask;
        }
    }
    #[inline]
    fn has(&self, k: u64) -> bool {
        k != 0 && self.get(k).is_some()
    }
}

#[inline]
fn apply(op: u8, a: u64, b: u64, lim: u64) -> Option<u64> {
    let v = match op {
        0 => a.checked_add(b)?,
        1 => {
            if a > b {
                a - b
            } else {
                return None;
            }
        }
        2 => {
            let p = a as u128 * b as u128;
            if p > lim as u128 {
                return None;
            }
            p as u64
        }
        _ => {
            if b == 0 || a % b != 0 {
                return None;
            }
            a / b
        }
    };
    if v >= 1 && v <= lim {
        Some(v)
    } else {
        None
    }
}

// The 6 ways value a combines with some other value x to give t: returns candidate x and the
// instruction (op, left, right) as values. Used both for "is t one step from the pool" and
// for backward inverses.
#[inline]
fn inverses(t: u64, a: u64, lim: u64, out: &mut [(u64, u8, u64, u64); 6]) -> usize {
    let mut n = 0;
    if t > a {
        out[n] = (t - a, 0, a, t - a);
        n += 1;
    } // a + x
    if a > t {
        out[n] = (a - t, 1, a, a - t);
        n += 1;
    } // a - x
    if let Some(x) = t.checked_add(a) {
        if x <= lim {
            out[n] = (x, 1, x, a);
            n += 1;
        }
    } // x - a
    if t % a == 0 {
        out[n] = (t / a, 2, a, t / a);
        n += 1;
    } // a * x
    if a % t == 0 {
        out[n] = (a / t, 3, a, a / t);
        n += 1;
    } // a / x
    let p = t as u128 * a as u128;
    if p <= lim as u128 {
        out[n] = (p as u64, 3, p as u64, a);
        n += 1;
    } // x / a
    n
}

type Step = (u8, u64, u64, u64); // op, left value, right value, result

struct Solver<'a> {
    lim: u64,
    base: &'a [u64],
    set: &'a VMap,
    extra: Vec<u64>,
    gf1: &'a VMap,
    alive: &'a [bool],
    work: u64,
    work_cap: u64,
    bc_depth: usize,
}

impl<'a> Solver<'a> {
    #[inline]
    fn has(&self, x: u64) -> bool {
        self.set.has(x) || self.extra.contains(&x)
    }
    #[inline]
    fn step_with(&self, a: u64, t: u64) -> Option<Step> {
        let mut buf = [(0u64, 0u8, 0u64, 0u64); 6];
        let n = inverses(t, a, self.lim, &mut buf);
        for &(x, op, l, r) in &buf[..n] {
            if self.has(x) {
                return Some((op, l, r, t));
            }
        }
        None
    }
    fn direct(&mut self, t: u64) -> Option<Step> {
        self.work += self.base.len() as u64;
        for &a in self.base.iter() {
            if let Some(s) = self.step_with(a, t) {
                return Some(s);
            }
        }
        for i in 0..self.extra.len() {
            let a = self.extra[i];
            if let Some(s) = self.step_with(a, t) {
                return Some(s);
            }
        }
        None
    }
    fn direct_base(&self, t: u64) -> bool {
        self.base.iter().any(|&a| self.step_with(a, t).is_some())
    }
    #[inline]
    fn f1_valid(&self, w: u32) -> bool {
        self.alive[((w >> 12) & 0xfff) as usize] && self.alive[(w & 0xfff) as usize]
    }
    #[inline]
    fn in_f1(&self, x: u64) -> bool {
        if let Some(w) = self.gf1.get(x) {
            if self.f1_valid(w) || self.direct_base(x) {
                return true;
            }
        }
        for &e in &self.extra {
            if self.step_with(e, x).is_some() {
                return true;
            }
        }
        false
    }

    // Produce all of r within s steps. Returns the steps in order.
    fn solve(&mut self, r_in: &[u64], s: usize, depth: usize) -> Option<Vec<Step>> {
        if self.work > self.work_cap {
            return None;
        }
        let mark = self.extra.len();
        let mut r: Vec<u64> = r_in.iter().copied().filter(|&t| !self.has(t)).collect();
        let mut steps: Vec<Step> = Vec::new();
        loop {
            let mut changed = false;
            let mut i = 0;
            while i < r.len() {
                if steps.len() >= s {
                    break;
                }
                if let Some(st) = self.direct(r[i]) {
                    steps.push(st);
                    self.extra.push(r[i]);
                    r.swap_remove(i);
                    changed = true;
                } else {
                    i += 1;
                }
            }
            if !changed {
                break;
            }
        }
        if r.is_empty() {
            self.extra.truncate(mark);
            return Some(steps);
        }
        if steps.len() >= s {
            self.extra.truncate(mark);
            return None;
        }
        let rem = s - steps.len();
        if r.len() >= rem {
            self.extra.truncate(mark);
            return None;
        }
        let free = rem - r.len();
        let lim = self.lim;
        let mut cand: Vec<u64> = Vec::new();
        let mut seen: HashSet<u64> = HashSet::new();
        let mut buf = [(0u64, 0u8, 0u64, 0u64); 6];
        let mut buf2 = [(0u64, 0u8, 0u64, 0u64); 6];
        let pool_len = self.base.len() + self.extra.len();
        for &t in &r {
            // A: x combines with a pool value to give t
            for k in 0..pool_len {
                let a = if k < self.base.len() { self.base[k] } else { self.extra[k - self.base.len()] };
                let n = inverses(t, a, lim, &mut buf);
                for &(x, _, _, _) in &buf[..n] {
                    if x >= 1 && x <= lim && !self.has(x) && !seen.contains(&x) && self.in_f1(x) {
                        seen.insert(x);
                        cand.push(x);
                    }
                }
            }
            if t % 2 == 0 {
                let x = t / 2;
                if !self.has(x) && !seen.contains(&x) && self.in_f1(x) {
                    seen.insert(x);
                    cand.push(x);
                }
            }
            let q = (t as f64).sqrt() as u64;
            for x in q.saturating_sub(1)..=q + 1 {
                if x >= 2 && (x as u128 * x as u128) == t as u128 && !self.has(x) && !seen.contains(&x) && self.in_f1(x) {
                    seen.insert(x);
                    cand.push(x);
                }
            }
            if free >= 2 && depth <= self.bc_depth {
                // B: chain x -> y -> t with pool partners
                for k in 0..pool_len {
                    let a = if k < self.base.len() { self.base[k] } else { self.extra[k - self.base.len()] };
                    let n = inverses(t, a, lim, &mut buf);
                    for &(y, _, _, _) in &buf[..n] {
                        if self.has(y) {
                            continue;
                        }
                        self.work += pool_len as u64;
                        for k2 in 0..pool_len {
                            let a2 = if k2 < self.base.len() { self.base[k2] } else { self.extra[k2 - self.base.len()] };
                            let n2 = inverses(y, a2, lim, &mut buf2);
                            for &(x, _, _, _) in &buf2[..n2] {
                                if !self.has(x) && !seen.contains(&x) && self.in_f1(x) {
                                    seen.insert(x);
                                    cand.push(x);
                                }
                            }
                        }
                    }
                }
                // C: t = x op x2 with both new (x in F1, x2 in F1 or built from x)
                let gf1 = self.gf1;
                self.work += gf1.list.len() as u64 * 2;
                for &x in &gf1.list {
                    if self.has(x) || seen.contains(&x) || !self.f1_valid(gf1.get(x).unwrap()) {
                        continue;
                    }
                    let n = inverses(t, x, lim, &mut buf);
                    let mut ok = false;
                    for &(x2, _, _, _) in &buf[..n] {
                        if x2 != x && !self.has(x2) && (self.step_with(x, x2).is_some() || self.in_f1(x2)) {
                            ok = true;
                            break;
                        }
                    }
                    if ok {
                        seen.insert(x);
                        cand.push(x);
                    }
                }
            }
        }
        for &x in &cand {
            if self.work > self.work_cap {
                break;
            }
            let st = match self.direct(x) {
                Some(s) => s,
                None => continue,
            };
            self.extra.push(x);
            if let Some(sub) = self.solve(&r, rem - 1, depth + 1) {
                steps.push(st);
                steps.extend(sub);
                self.extra.truncate(mark);
                return Some(steps);
            }
            self.extra.pop();
        }
        self.extra.truncate(mark);
        None
    }
}

// ---------------- puzzles / programs ----------------
#[derive(Clone)]
struct Puzzle {
    id: String,
    start: Vec<u64>,
    targets: Vec<u64>,
    lim: u64,
}

#[derive(Clone, Copy)]
struct Node {
    op: u8, // 255 = start value
    a: u32,
    b: u32,
    v: u64,
}

type RegProg = Vec<(u8, u8, u8, u8)>;

fn simulate(p: &Puzzle, prog: &RegProg) -> Result<usize, String> {
    if prog.len() > 4096 {
        return Err("too long".into());
    }
    let mut regs: Vec<Option<u64>> = vec![None; NREG];
    for (k, &v) in p.start.iter().enumerate() {
        regs[k] = Some(v);
    }
    let mut rem: HashSet<u64> = p.targets.iter().copied().collect();
    for r in regs.iter().flatten() {
        rem.remove(r);
    }
    for (pc, &(op, i, j, d)) in prog.iter().enumerate() {
        let a = regs[i as usize].ok_or(format!("{} undefined", pc))?;
        let b = regs[j as usize].ok_or(format!("{} undefined", pc))?;
        let v = apply(op, a, b, p.lim).ok_or(format!("{} bad op", pc))?;
        regs[d as usize] = Some(v);
        rem.remove(&v);
    }
    if !rem.is_empty() {
        return Err(format!("{} targets missing", rem.len()));
    }
    let text = prog_json(prog);
    if text.len() > 128 * 1024 {
        return Err("too big".into());
    }
    Ok(prog.len())
}

fn to_ssa(p: &Puzzle, prog: &RegProg) -> Vec<Node> {
    let mut nodes: Vec<Node> = Vec::new();
    let mut map: Vec<i64> = vec![-1; NREG];
    for (k, &v) in p.start.iter().enumerate() {
        nodes.push(Node { op: 255, a: 0, b: 0, v });
        map[k] = k as i64;
    }
    for &(op, i, j, d) in prog {
        let a = map[i as usize] as u32;
        let b = map[j as usize] as u32;
        let v = apply(op, nodes[a as usize].v, nodes[b as usize].v, p.lim).expect("invalid input program");
        nodes.push(Node { op, a, b, v });
        map[d as usize] = (nodes.len() - 1) as i64;
    }
    nodes
}

// dedupe equal values (redirect to first occurrence) and remove dead code
fn clean(nstart: usize, nodes: &[Node], tset: &VMap) -> Vec<Node> {
    let mut first = VMap::new(nodes.len());
    let mut remap = vec![0u32; nodes.len()];
    let mut out: Vec<Node> = Vec::with_capacity(nodes.len());
    for (i, n) in nodes.iter().enumerate() {
        if i < nstart {
            first.insert(n.v, out.len() as u32);
            remap[i] = out.len() as u32;
            out.push(*n);
            continue;
        }
        if let Some(f) = first.get(n.v) {
            remap[i] = f;
            continue;
        }
        let nn = Node { op: n.op, a: remap[n.a as usize], b: remap[n.b as usize], v: n.v };
        first.insert(n.v, out.len() as u32);
        remap[i] = out.len() as u32;
        out.push(nn);
    }
    // DCE
    let mut need = vec![false; out.len()];
    for i in (0..out.len()).rev() {
        if i < nstart || tset.has(out[i].v) {
            need[i] = true;
        }
        if need[i] && i >= nstart {
            need[out[i].a as usize] = true;
            need[out[i].b as usize] = true;
        }
    }
    let mut remap2 = vec![0u32; out.len()];
    let mut res = Vec::with_capacity(out.len());
    for i in 0..out.len() {
        if !need[i] {
            continue;
        }
        let mut n = out[i];
        if i >= nstart {
            n.a = remap2[n.a as usize];
            n.b = remap2[n.b as usize];
        }
        remap2[i] = res.len() as u32;
        res.push(n);
    }
    res
}

fn alloc(nstart: usize, nodes: &[Node]) -> Option<RegProg> {
    let n = nodes.len();
    let mut last = vec![usize::MAX; n];
    for i in nstart..n {
        last[nodes[i].a as usize] = i;
        last[nodes[i].b as usize] = i;
    }
    let mut free = [true; NREG];
    let mut reg = vec![0u8; n];
    for k in 0..nstart {
        reg[k] = k as u8;
        free[k] = last[k] == usize::MAX;
    }
    let mut out = Vec::with_capacity(n - nstart);
    for i in nstart..n {
        let a = nodes[i].a as usize;
        let b = nodes[i].b as usize;
        let (ra, rb) = (reg[a], reg[b]);
        if last[a] == i {
            free[ra as usize] = true;
        }
        if last[b] == i {
            free[rb as usize] = true;
        }
        let d = (0..NREG).find(|&r| free[r])?;
        free[d] = false;
        reg[i] = d as u8;
        if last[i] == usize::MAX {
            free[d] = true;
        }
        out.push((nodes[i].op, ra, rb, d as u8));
    }
    Some(out)
}


// topological order preferring original index (new nodes get key = max(parent)+0.5)
fn topo(nstart: usize, nodes: &[Node]) -> Option<Vec<Node>> {
    use std::cmp::Reverse;
    use std::collections::BinaryHeap;
    let n = nodes.len();
    let mut key = vec![0f64; n];
    for i in 0..n {
        key[i] = i as f64;
    }
    let orig = n;
    for i in nstart..n {
        if i >= orig {
            continue;
        }
    }
    let mut indeg = vec![0u32; n];
    let mut ch: Vec<Vec<u32>> = vec![Vec::new(); n];
    for i in nstart..n {
        let (a, b) = (nodes[i].a as usize, nodes[i].b as usize);
        indeg[i] += 1;
        ch[a].push(i as u32);
        if b != a {
            indeg[i] += 1;
            ch[b].push(i as u32);
        }
    }
    let mut heap = BinaryHeap::new();
    for i in 0..nstart {
        heap.push(Reverse((0u64, i as u32)));
    }
    let k = |i: usize| -> u64 { (key[i] * 2.0) as u64 };
    let mut order = Vec::with_capacity(n);
    let mut pos = vec![u32::MAX; n];
    // starts must keep their positions 0..nstart
    while let Some(Reverse((_, i))) = heap.pop() {
        let i = i as usize;
        pos[i] = order.len() as u32;
        order.push(i);
        for &c in &ch[i] {
            let c = c as usize;
            indeg[c] -= 1;
            if indeg[c] == 0 {
                heap.push(Reverse((k(c), c as u32)));
            }
        }
    }
    if order.len() != n {
        return None;
    }
    let mut out = Vec::with_capacity(n);
    for &i in &order {
        let mut nd = nodes[i];
        if i >= nstart {
            nd.a = pos[nd.a as usize];
            nd.b = pos[nd.b as usize];
        }
        out.push(nd);
    }
    Some(out)
}

fn prog_json(prog: &RegProg) -> String {
    let mut s = String::from("[");
    for (k, &(op, i, j, d)) in prog.iter().enumerate() {
        if k > 0 {
            s.push(',');
        }
        s.push_str(&format!("[\"{}\",{},{},{}]", OPS[op as usize], i, j, d));
    }
    s.push(']');
    s
}

// ---------------- LNS ----------------
struct Lns<'a> {
    p: &'a Puzzle,
    nstart: usize,
    tset: VMap,
    kmax: usize,
    sets_cap: usize,
    work_cap: u64,
    gf1: VMap,
    pair_kmax: usize,
    cone_s: usize,
}

impl<'a> Lns<'a> {
    // connected sets of non-start nodes containing v, all other members < v (ESU style)
    fn sets_for(&self, nodes: &[Node], children: &[Vec<u32>], v: usize) -> Vec<Vec<u32>> {
        let nstart = self.nstart;
        let neigh = |u: usize| -> Vec<u32> {
            let mut r = Vec::new();
            if u >= nstart {
                let (a, b) = (nodes[u].a as usize, nodes[u].b as usize);
                if a >= nstart {
                    r.push(a as u32);
                }
                if b >= nstart && b != a {
                    r.push(b as u32);
                }
            }
            for &c in &children[u] {
                if !r.contains(&c) {
                    r.push(c);
                }
            }
            r
        };
        let mut out: Vec<Vec<u32>> = Vec::new();
        fn rec(
            sub: &mut Vec<u32>,
            ext: Vec<u32>,
            v: usize,
            kmax: usize,
            cap: usize,
            out: &mut Vec<Vec<u32>>,
            neigh: &dyn Fn(usize) -> Vec<u32>,
        ) {
            if sub.len() >= 2 {
                out.push(sub.clone());
            }
            if sub.len() >= kmax || out.len() >= cap {
                return;
            }
            let mut ext = ext;
            while let Some(w) = ext.pop() {
                if out.len() >= cap {
                    return;
                }
                let mut ext2 = ext.clone();
                let subn: Vec<u32> = sub.iter().flat_map(|&s| neigh(s as usize)).collect();
                for u in neigh(w as usize) {
                    if (u as usize) < v && !sub.contains(&u) && u != w && !ext2.contains(&u) && !subn.contains(&u) {
                        ext2.push(u);
                    }
                }
                sub.push(w);
                rec(sub, ext2, v, kmax, cap, out, neigh);
                sub.pop();
            }
        }
        let ext: Vec<u32> = neigh(v).into_iter().filter(|&u| (u as usize) < v).collect();
        let mut sub = vec![v as u32];
        rec(&mut sub, ext, v, self.kmax, self.sets_cap, &mut out, &neigh);
        out
    }


    // exclusive (private) cone of u: u plus non-target ancestors whose consumers all lie inside
    fn cone(&self, nodes: &[Node], children: &[Vec<u32>], u: usize) -> Vec<u32> {
        let mut c = vec![u as u32];
        loop {
            let mut grew = false;
            let mut i = 0;
            while i < c.len() {
                let m = c[i] as usize;
                i += 1;
                if m < self.nstart {
                    continue;
                }
                for par in [nodes[m].a as usize, nodes[m].b as usize] {
                    if par < self.nstart || c.contains(&(par as u32)) || self.tset.has(nodes[par].v) {
                        continue;
                    }
                    if children[par].iter().all(|x| c.contains(x)) {
                        c.push(par as u32);
                        grew = true;
                    }
                }
            }
            if !grew || c.len() > 40 {
                break;
            }
        }
        c
    }

    // Shared-helper move: new value h (one step from existing values) such that several nodes u
    // can be redefined as u = h op p; their private cones then become dead code.
    fn helper_moves(&mut self, nodes: &[Node], children: &[Vec<u32>]) -> Option<Vec<Node>> {
        let n = nodes.len();
        let w = (n + 63) / 64;
        let mut desc = vec![0u64; n * w];
        for u in (0..n).rev() {
            for &c in &children[u] {
                let c = c as usize;
                desc[u * w + c / 64] |= 1 << (c % 64);
                for k in 0..w {
                    let x = desc[c * w + k];
                    desc[u * w + k] |= x;
                }
            }
        }
        let cones: Vec<Vec<u32>> = (0..n).map(|u| if u < self.nstart { vec![] } else { self.cone(nodes, children, u) }).collect();
        let mut vidx = VMap::new(n);
        for i in 0..n {
            vidx.insert(nodes[i].v, i as u32);
        }
        // entries: (h, u, op, h_left, p)
        let mut ent: Vec<(u64, u32, u8, bool, u32)> = Vec::new();
        let lim = self.p.lim;
        let mut buf = [(0u64, 0u8, 0u64, 0u64); 6];
        for u in self.nstart..n {
            if cones[u].len() < 2 {
                continue;
            }
            let t = nodes[u].v;
            for p in 0..n {
                if p == u || cones[u].contains(&(p as u32)) || desc[u * w + p / 64] >> (p % 64) & 1 == 1 {
                    continue;
                }
                let k = inverses(t, nodes[p].v, lim, &mut buf);
                for &(h, op, l, _r) in &buf[..k] {
                    // instruction is (op, l, r) = t; h is the operand that is not p's value
                    let h_left = l == h;
                    ent.push((h, u as u32, op, h_left, p as u32));
                }
            }
            if t % 2 == 0 {
                ent.push((t / 2, u as u32, 0, true, u32::MAX));
            }
        }
        ent.sort_unstable_by_key(|e| (e.0, e.1));
        let mut i = 0;
        let mut tried = 0usize;
        while i < ent.len() {
            let mut j = i;
            while j < ent.len() && ent[j].0 == ent[i].0 {
                j += 1;
            }
            let h = ent[i].0;
            // distinct u, disjoint cones, estimated gain
            let mut chosen: Vec<usize> = Vec::new();
            let mut used: Vec<u32> = Vec::new();
            let mut est: i64 = 0;
            for (off, e) in ent[i..j].iter().enumerate() {
                let u = e.1 as usize;
                if chosen.iter().any(|&c| ent[c].1 as usize == u) {
                    continue;
                }
                if cones[u].iter().any(|x| used.contains(x)) {
                    continue;
                }
                used.extend(cones[u].iter());
                est += cones[u].len() as i64 - 1;
                chosen.push(i + off);
            }
            let existing = vidx.get(h);
            let in1 = existing.is_some() || self.gf1.get(h).is_some();
            let cost = if existing.is_some() { 0 } else if in1 { 1 } else { 2 };
            // two-step helper: h = g op q with g one step from existing values
            let mut two: Option<(u8, u64, bool, u32)> = None; // op, g, g_left, q
            if !in1 && chosen.len() >= 2 && est - 2 >= 1 {
                for q in 0..n {
                    let k = inverses(h, nodes[q].v, lim, &mut buf);
                    for &(g, op, l, _) in &buf[..k] {
                        if self.gf1.get(g).is_some() && vidx.get(g).is_none() {
                            two = Some((op, g, l == g, q as u32));
                            break;
                        }
                    }
                    if two.is_some() {
                        break;
                    }
                }
                if two.is_none() {
                    i = j;
                    continue;
                }
            }
            if chosen.len() >= 2 && est - cost >= 1 {
                // producer of h
                let mut newn: Vec<Node> = nodes.to_vec();
                let hidx: u32 = match existing {
                    Some(x) => x,
                    None => {
                        let target_h = h;
                        let h = match two { Some((_, g, _, _)) => g, None => h };
                        let wv = match self.gf1.get(h) {
                            Some(x) => x,
                            None => {
                                i = j;
                                continue;
                            }
                        };
                        let (a, b) = (((wv >> 12) & 0xfff) as usize, (wv & 0xfff) as usize);
                        let (va, vb) = (nodes[a].v, nodes[b].v);
                        let mut def = None;
                        for op in 0..4u8 {
                            if apply(op, va, vb, lim) == Some(h) {
                                def = Some((op, a, b));
                                break;
                            }
                            if apply(op, vb, va, lim) == Some(h) {
                                def = Some((op, b, a));
                                break;
                            }
                        }
                        let (op, a, b) = match def {
                            Some(d) => d,
                            None => {
                                i = j;
                                continue;
                            }
                        };
                        newn.push(Node { op, a: a as u32, b: b as u32, v: h });
                        let gi = (newn.len() - 1) as u32;
                        match two {
                            None => gi,
                            Some((op2, _, g_left, q)) => {
                                let (a2, b2) = if g_left { (gi, q) } else { (q, gi) };
                                if apply(op2, newn[a2 as usize].v, newn[b2 as usize].v, lim) != Some(target_h) {
                                    i = j;
                                    continue;
                                }
                                newn.push(Node { op: op2, a: a2, b: b2, v: target_h });
                                (newn.len() - 1) as u32
                            }
                        }
                    }
                };
                for &c in &chosen {
                    let (_, u, op, h_left, p) = ent[c];
                    let p = if p == u32::MAX { hidx } else { p };
                    let (a, b) = if h_left { (hidx, p) } else { (p, hidx) };
                    if apply(op, newn[a as usize].v, newn[b as usize].v, lim) != Some(newn[u as usize].v) {
                        continue;
                    }
                    newn[u as usize] = Node { op, a, b, v: nodes[u as usize].v };
                }
                tried += 1;
                if let Some(sorted) = topo(self.nstart, &newn) {
                    let cand = clean(self.nstart, &sorted, &self.tset);
                    if cand.len() < nodes.len() {
                        if let Some(rp) = alloc(self.nstart, &cand) {
                            if simulate(self.p, &rp).is_ok() {
                                return Some(cand);
                            }
                        }
                    }
                }
            }
            i = j;
        }
        let _ = tried;
        None
    }

    fn build_gf1(&mut self, nodes: &[Node]) {
        self.gf1.clear();
        let lim = self.p.lim;
        let n = nodes.len().min(4096);
        for i in 0..n {
            let x = nodes[i].v;
            for j in i..n {
                let y = nodes[j].v;
                let w = ((i as u32) << 12) | j as u32;
                if let Some(v) = x.checked_add(y) {
                    if v <= lim {
                        self.gf1.insert(v, w);
                    }
                }
                if x != y {
                    self.gf1.insert(if x > y { x - y } else { y - x }, w);
                }
                let p = x as u128 * y as u128;
                if p <= lim as u128 {
                    self.gf1.insert(p as u64, w);
                }
                if x != y && x % y == 0 {
                    self.gf1.insert(x / y, w);
                }
                if x != y && y % x == 0 {
                    self.gf1.insert(y / x, w);
                }
            }
        }
    }

    // u plus private non-target ancestors (all their consumers inside the set), size <= 3
    fn upper_sets(&self, nodes: &[Node], children: &[Vec<u32>], u: usize) -> Vec<Vec<u32>> {
        let mut out = vec![vec![u as u32]];
        let mut i = 0;
        while i < out.len() {
            let cur = out[i].clone();
            i += 1;
            if cur.len() >= 3 {
                continue;
            }
            for &m in &cur {
                let m = m as usize;
                if m < self.nstart {
                    continue;
                }
                for par in [nodes[m].a as usize, nodes[m].b as usize] {
                    if par < self.nstart || cur.contains(&(par as u32)) || self.tset.has(nodes[par].v) {
                        continue;
                    }
                    if children[par].iter().all(|c| cur.contains(c)) {
                        let mut nx = cur.clone();
                        nx.push(par as u32);
                        let mut key = nx.clone();
                        key.sort();
                        if !out.iter().any(|o| {
                            let mut k2 = o.clone();
                            k2.sort();
                            k2 == key
                        }) {
                            out.push(nx);
                        }
                    }
                }
            }
        }
        out
    }

    fn try_set(&mut self, nodes: &[Node], children: &[Vec<u32>], d: &[u32]) -> Option<Vec<Node>> {
        self.try_set_s(nodes, children, d, d.len() - 1, 0)
    }

    fn try_set_s(&mut self, nodes: &[Node], children: &[Vec<u32>], d: &[u32], smax: usize, bc_depth: usize) -> Option<Vec<Node>> {
        let n = nodes.len();
        let k = d.len();
        let mut in_d = vec![false; n];
        for &x in d {
            in_d[x as usize] = true;
        }
        let mut r: Vec<u64> = Vec::new();
        for &x in d {
            let x = x as usize;
            if self.tset.has(nodes[x].v) || children[x].iter().any(|&c| !in_d[c as usize]) {
                r.push(nodes[x].v);
            }
        }
        if r.len() >= k || r.len() > smax {
            return None;
        }
        let dmin = *d.iter().min().unwrap() as usize;
        let mut fc = vec![false; n];
        for i in dmin + 1..n {
            if in_d[i] || i < self.nstart {
                continue;
            }
            let (a, b) = (nodes[i].a as usize, nodes[i].b as usize);
            if in_d[a] || in_d[b] || fc[a] || fc[b] {
                fc[i] = true;
            }
        }
        let mut base: Vec<u64> = Vec::with_capacity(n);
        let mut set = VMap::new(n);
        let mut alive = vec![false; n];
        for i in 0..n {
            if !in_d[i] && !fc[i] {
                set.insert(nodes[i].v, i as u32);
                base.push(nodes[i].v);
                alive[i] = true;
            }
        }
        let mut sv = Solver { lim: self.p.lim, base: &base, set: &set, extra: Vec::new(), gf1: &self.gf1, alive: &alive, work: 0, work_cap: self.work_cap, bc_depth };
        let steps = sv.solve(&r, smax.min(k - 1), 0)?;
        if steps.len() >= k {
            return None;
        }
        // rebuild: pool nodes, new steps, forward-cone nodes
        let mut newn: Vec<Node> = Vec::with_capacity(n);
        let mut remap = vec![u32::MAX; n];
        let mut vmap = VMap::new(n + 8);
        for i in 0..n {
            if !in_d[i] && !fc[i] {
                let mut nd = nodes[i];
                if i >= self.nstart {
                    nd.a = remap[nd.a as usize];
                    nd.b = remap[nd.b as usize];
                }
                remap[i] = newn.len() as u32;
                vmap.insert(nd.v, newn.len() as u32);
                newn.push(nd);
            }
        }
        for &(op, l, rr, res) in &steps {
            let a = vmap.get(l)?;
            let b = vmap.get(rr)?;
            vmap.insert(res, newn.len() as u32);
            newn.push(Node { op, a, b, v: res });
        }
        for &x in d {
            remap[x as usize] = vmap.get(nodes[x as usize].v).unwrap_or(u32::MAX);
        }
        for i in 0..n {
            if fc[i] {
                let mut nd = nodes[i];
                nd.a = remap[nd.a as usize];
                nd.b = remap[nd.b as usize];
                if nd.a == u32::MAX || nd.b == u32::MAX {
                    return None;
                }
                remap[i] = newn.len() as u32;
                newn.push(nd);
            }
        }
        Some(newn)
    }

    fn improve(&mut self, mut nodes: Vec<Node>, deadline: Instant) -> Vec<Node> {
        nodes = clean(self.nstart, &nodes, &self.tset);
        'outer: loop {
            if Instant::now() > deadline {
                break;
            }
            let n = nodes.len();
            let mut children: Vec<Vec<u32>> = vec![Vec::new(); n];
            for i in self.nstart..n {
                let (a, b) = (nodes[i].a, nodes[i].b);
                children[a as usize].push(i as u32);
                if b != a {
                    children[b as usize].push(i as u32);
                }
            }
            self.build_gf1(&nodes);
            if let Some(cand) = self.helper_moves(&nodes, &children) {
                nodes = cand;
                continue 'outer;
            }
            if self.cone_s >= 2 {
                // full exclusive-cone rebuild: v's private cone (any size) re-made in <= cone_s steps
                for v in (self.nstart..n).rev() {
                    if Instant::now() > deadline {
                        break 'outer;
                    }
                    let d = self.cone(&nodes, &children, v);
                    if d.len() < 3 || (d.len() <= self.kmax && d.len() - 1 <= 3) {
                        continue;
                    }
                    let smax = self.cone_s.min(d.len() - 1);
                    if let Some(cand) = self.try_set_s(&nodes, &children, &d, smax, 1) {
                        let cand = clean(self.nstart, &cand, &self.tset);
                        if cand.len() < nodes.len() {
                            if let Some(rp) = alloc(self.nstart, &cand) {
                                if simulate(self.p, &rp).is_ok() {
                                    nodes = cand;
                                    continue 'outer;
                                }
                            }
                        }
                    }
                }
            }
            if self.kmax < 2 && self.pair_kmax < 4 {
                break;
            }
            if self.pair_kmax >= 4 {
                // upper private sub-cones per node, then unions of two disjoint ones
                let ups: Vec<Vec<u32>> = (self.nstart..n).flat_map(|u| self.upper_sets(&nodes, &children, u)).collect();
                for x in 0..ups.len() {
                    if Instant::now() > deadline {
                        break 'outer;
                    }
                    for y in x + 1..ups.len() {
                        let (a, b) = (&ups[x], &ups[y]);
                        if a.len() + b.len() < 4 || a.len() + b.len() > self.pair_kmax || a[0] == b[0] {
                            continue;
                        }
                        if a.iter().any(|q| b.contains(q)) {
                            continue;
                        }
                        let d: Vec<u32> = a.iter().chain(b.iter()).copied().collect();
                        if let Some(cand) = self.try_set(&nodes, &children, &d) {
                            let cand = clean(self.nstart, &cand, &self.tset);
                            if cand.len() < nodes.len() {
                                if let Some(rp) = alloc(self.nstart, &cand) {
                                    if simulate(self.p, &rp).is_ok() {
                                        nodes = cand;
                                        continue 'outer;
                                    }
                                }
                            }
                        }
                    }
                }
            }
            for v in (self.nstart..n).rev() {
                if Instant::now() > deadline {
                    break 'outer;
                }
                let sets = self.sets_for(&nodes, &children, v);
                for d in sets {
                    if let Some(cand) = self.try_set(&nodes, &children, &d) {
                        let cand = clean(self.nstart, &cand, &self.tset);
                        if cand.len() < nodes.len() {
                            if let Some(rp) = alloc(self.nstart, &cand) {
                                if simulate(self.p, &rp).is_ok() {
                                    nodes = cand;
                                    continue 'outer;
                                }
                            }
                        }
                    }
                }
            }
            break;
        }
        nodes
    }
}

// ---------------- CSV ----------------
fn parse_csv(text: &str) -> Vec<Vec<String>> {
    let mut rows = Vec::new();
    let mut row = Vec::new();
    let mut field = String::new();
    let mut inq = false;
    let mut chars = text.chars().peekable();
    while let Some(c) = chars.next() {
        if inq {
            if c == '"' {
                if chars.peek() == Some(&'"') {
                    field.push('"');
                    chars.next();
                } else {
                    inq = false;
                }
            } else {
                field.push(c);
            }
        } else {
            match c {
                '"' => inq = true,
                ',' => row.push(std::mem::take(&mut field)),
                '\n' => {
                    row.push(std::mem::take(&mut field));
                    rows.push(std::mem::take(&mut row));
                }
                '\r' => {}
                _ => field.push(c),
            }
        }
    }
    if !field.is_empty() || !row.is_empty() {
        row.push(field);
        rows.push(row);
    }
    rows
}

fn parse_nums(s: &str) -> Vec<u64> {
    s.trim_matches(|c| c == '[' || c == ']')
        .split(',')
        .filter(|x| !x.trim().is_empty())
        .map(|x| x.trim().parse().unwrap())
        .collect()
}

fn parse_prog(s: &str) -> RegProg {
    let mut out = Vec::new();
    let inner = s.trim();
    let inner = &inner[1..inner.len() - 1];
    for part in inner.split(']') {
        let part = part.trim_start_matches(',').trim_start_matches('[');
        if part.trim().is_empty() {
            continue;
        }
        let f: Vec<&str> = part.split(',').map(|x| x.trim()).collect();
        let op = match f[0].trim_matches('"') {
            "+" => 0,
            "-" => 1,
            "*" => 2,
            "/" => 3,
            o => panic!("bad op {}", o),
        };
        out.push((op, f[1].parse().unwrap(), f[2].parse().unwrap(), f[3].parse().unwrap()));
    }
    out
}

fn write_csv(path: &str, ids: &[String], progs: &[RegProg]) {
    let tmp = format!("{}.tmp", path);
    let mut f = std::io::BufWriter::new(std::fs::File::create(&tmp).unwrap());
    writeln!(f, "id,program").unwrap();
    for (id, p) in ids.iter().zip(progs) {
        writeln!(f, "{},\"{}\"", id, prog_json(p).replace('"', "\"\"")).unwrap();
    }
    drop(f);
    std::fs::rename(&tmp, path).unwrap();
}

fn main() {
    let args: Vec<String> = std::env::args().collect();
    if args.len() < 4 {
        eprintln!("usage: elf_lns PUZZLES SUB OUT [seconds=600] [kmax=4] [threads=4] [per_puzzle_s=60] [work_cap=3e7] [order=asc|desc]");
        std::process::exit(2);
    }
    let secs: u64 = args.get(4).map(|s| s.parse().unwrap()).unwrap_or(600);
    let kmax: usize = args.get(5).map(|s| s.parse().unwrap()).unwrap_or(4);
    let threads: usize = args.get(6).map(|s| s.parse().unwrap()).unwrap_or(4);
    let per_puzzle: u64 = args.get(7).map(|s| s.parse().unwrap()).unwrap_or(60);
    let work_cap: u64 = args.get(8).map(|s| s.parse::<f64>().unwrap() as u64).unwrap_or(30_000_000);
    let order = args.get(9).cloned().unwrap_or("asc".into());
    let pair_kmax: usize = args.get(10).map(|s| s.parse().unwrap()).unwrap_or(0);
    let cone_s: usize = args.get(11).map(|s| s.parse().unwrap()).unwrap_or(0);
    let t0 = Instant::now();
    let deadline_all = t0 + Duration::from_secs(secs);

    let ptext = std::fs::read_to_string(&args[1]).unwrap();
    let prows = parse_csv(&ptext);
    let hdr = &prows[0];
    let col = |n: &str| hdr.iter().position(|h| h == n).unwrap();
    let (ci, cs, ct, cl) = (col("id"), col("starting_values"), col("targets"), col("value_limit"));
    let mut puzzles: Vec<Puzzle> = Vec::new();
    for r in &prows[1..] {
        if r.len() < hdr.len() {
            continue;
        }
        puzzles.push(Puzzle { id: r[ci].clone(), start: parse_nums(&r[cs]), targets: parse_nums(&r[ct]), lim: r[cl].parse().unwrap() });
    }
    let stext = std::fs::read_to_string(&args[2]).unwrap();
    let srows = parse_csv(&stext);
    let ids: Vec<String> = puzzles.iter().map(|p| p.id.clone()).collect();
    let pos: std::collections::HashMap<String, usize> = ids.iter().enumerate().map(|(i, x)| (x.clone(), i)).collect();
    // every row is a seed; several rows per puzzle allowed. Best = shortest valid seed.
    let mut seeds: Vec<(usize, RegProg)> = Vec::new();
    for r in &srows[1..] {
        if r.len() >= 2 {
            if let Some(&pi) = pos.get(&r[0]) {
                let pr = parse_prog(&r[1]);
                if simulate(&puzzles[pi], &pr).is_ok() {
                    seeds.push((pi, pr));
                }
            }
        }
    }
    let mut progs: Vec<Option<RegProg>> = vec![None; puzzles.len()];
    for (pi, pr) in &seeds {
        if progs[*pi].as_ref().map_or(true, |b| pr.len() < b.len()) {
            progs[*pi] = Some(pr.clone());
        }
    }
    let mut progs: Vec<RegProg> = progs.into_iter().map(|x| x.expect("puzzle without a valid program")).collect();
    let mut base_total = 0;
    for (p, pr) in puzzles.iter().zip(&progs) {
        base_total += simulate(p, pr).expect("baseline invalid");
    }
    eprintln!("loaded {} puzzles, {} seeds, baseline total {}", puzzles.len(), seeds.len(), base_total);

    // order seeds by program length
    let mut idx: Vec<usize> = (0..seeds.len()).collect();
    idx.sort_by_key(|&i| seeds[i].1.len());
    if order == "desc" {
        idx.reverse();
    }
    let seeds = Arc::new(seeds);
    let best = Arc::new(Mutex::new(progs.clone()));
    let next = Arc::new(AtomicUsize::new(0));
    let gain = Arc::new(AtomicUsize::new(0));
    let puzzles = Arc::new(puzzles);
    let idx = Arc::new(idx);
    let out_path = args[3].clone();
    let ids_a = Arc::new(ids.clone());
    let last_save = Arc::new(Mutex::new(Instant::now()));
    let mut hs = Vec::new();
    for _ in 0..threads {
        let (best, next, gain, puzzles, idx, out_path, ids_a, last_save, seeds) =
            (best.clone(), next.clone(), gain.clone(), puzzles.clone(), idx.clone(), out_path.clone(), ids_a.clone(), last_save.clone(), seeds.clone());
        hs.push(std::thread::spawn(move || loop {
            let k = next.fetch_add(1, Ordering::SeqCst);
            if k >= idx.len() || Instant::now() > deadline_all {
                break;
            }
            let pi = seeds[idx[k]].0;
            let p = &puzzles[pi];
            let prog = seeds[idx[k]].1.clone();
            let mut tset = VMap::new(p.targets.len());
            let sset: HashSet<u64> = p.start.iter().copied().collect();
            for &t in &p.targets {
                if !sset.contains(&t) {
                    tset.insert(t, 0);
                }
            }
            let mut lns = Lns { p, nstart: p.start.len(), tset, kmax, sets_cap: 4000, work_cap, gf1: VMap::new(1 << 18), pair_kmax, cone_s };
            let nodes = to_ssa(p, &prog);
            let dl = std::cmp::min(deadline_all, Instant::now() + Duration::from_secs(per_puzzle));
            let res = lns.improve(nodes, dl);
            if let Some(rp) = alloc(lns.nstart, &res) {
                if let Ok(n) = simulate(p, &rp) {
                    if n < prog.len() {
                        eprintln!("[{:.0}s] seed {} {} -> {}", t0.elapsed().as_secs_f64(), p.id, prog.len(), n);
                    }
                    let mut b = best.lock().unwrap();
                    if n < b[pi].len() {
                        let g = b[pi].len() - n;
                        let tot = gain.fetch_add(g, Ordering::SeqCst) + g;
                        eprintln!("[{:.0}s] NEW BEST {} {} -> {} (total gain {})", t0.elapsed().as_secs_f64(), p.id, b[pi].len(), n, tot);
                        b[pi] = rp;
                        let mut ls = last_save.lock().unwrap();
                        if ls.elapsed() > Duration::from_secs(60) {
                            write_csv(&out_path, &ids_a, &b);
                            *ls = Instant::now();
                        }
                    }
                }
            }
            if k % 50 == 0 {
                eprintln!("[{:.0}s] progress {}/{} gain {}", t0.elapsed().as_secs_f64(), k, idx.len(), gain.load(Ordering::SeqCst));
            }
        }));
    }
    for h in hs {
        h.join().unwrap();
    }
    progs = best.lock().unwrap().clone();
    let mut total = 0;
    for (p, pr) in puzzles.iter().zip(&progs) {
        total += simulate(p, pr).expect("final invalid");
    }
    write_csv(&out_path, &ids, &progs);
    eprintln!("done: baseline {} -> {} (gain {}) in {:.0}s", base_total, total, base_total - total, t0.elapsed().as_secs_f64());
}
