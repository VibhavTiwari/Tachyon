// Checked host dimensions are in the range 1..64. For ReLU the output
// dimensions are rows by cols. A nonempty placeholder occupies rhs.
@group(0) @binding(0) var<storage, read> params: array<u32>;
@group(0) @binding(1) var<storage, read> lhs: array<f32>;
@group(0) @binding(2) var<storage, read> rhs: array<f32>;
@group(0) @binding(3) var<storage, read_write> out_cells: array<f32>;

@compute @workgroup_size(8, 8)
fn run(@builtin(global_invocation_id) gid: vec3<u32>) {
    let rows = params[0];
    let inner = params[1];
    let cols = params[2];
    if gid.x >= cols || gid.y >= rows { return; }
    let index = gid.y * cols + gid.x;
    if params[3] == 1u {
        out_cells[index] = max(0.0, lhs[index]);
        return;
    }
    var acc = 0.0;
    for (var k = 0u; k < inner; k++) {
        acc += lhs[gid.y * inner + k] * rhs[k * cols + gid.x];
    }
    out_cells[index] = acc;
}
