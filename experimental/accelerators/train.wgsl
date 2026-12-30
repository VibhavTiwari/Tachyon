// Sequential mini-example. One work item keeps the original online SGD
// order for an exact count of 960 successful updates. No competing writers.
enable f16;
@group(0) @binding(0) var<storage, read> params: array<u32>;
@group(0) @binding(1) var<storage, read> samples: array<f16>;
@group(0) @binding(2) var<storage, read> initial: array<f32>;
@group(0) @binding(3) var<storage, read_write> results: array<f32>;

@compute @workgroup_size(1)
fn run() {
    var w: array<f32, 6>;
    for (var j = 0u; j < 6u; j++) { w[j] = initial[j]; }
    var retries = 0u;
    var updates = 0u;
    var scale = f32(params[0]);
    // A nonzero status discards all outputs. Fit checks precede every
    // narrowing. Inputs and targets are range checked on the host.
    results[63] = 1.0;
    for (var epoch = 0u; epoch < 10u; epoch++) {
        for (var i = 0u; i < 121u; i++) {
            if i % 5u == 0u { continue; }
            let x = f32(samples[3u*i]);
            let y = f32(samples[3u*i+1u]);
            let truth = f32(samples[3u*i+2u]);
            let u = f32(f16(max(0.0, x*f32(f16(w[0])) + y*f32(f16(w[1])))));
            let v = f32(f16(max(0.0, x*f32(f16(w[2])) + y*f32(f16(w[3])))));
            let p = f32(f16(w[4]));
            let q = f32(f16(w[5]));
            let delta = 2.0 * (u*p + v*q - truth);
            let du = select(0.0, delta*p, u > 0.0);
            let dv = select(0.0, delta*q, v > 0.0);
            let grad = array<f32, 6>(du*x, du*y, dv*x, dv*y, delta*u, delta*v);
            // Retry on overflow before any parameter is changed.
            loop {
                var safe = true;
                for (var j = 0u; j < 6u; j++) {
                    if !(abs(grad[j]*scale) <= 65504.0) { safe = false; }
                }
                if safe { break; }
                if scale <= 1.0 { return; }
                scale = max(1.0, scale * 0.5);
                retries++;
            }
            for (var j = 0u; j < 6u; j++) {
                let g = f16(grad[j]*scale);
                w[j] -= 0.03 * (f32(g) / scale);
                if !(abs(w[j]) <= 1000.0) { return; }
            }
            updates++;
        }
        for (var j = 0u; j < 6u; j++) { results[epoch*6u+j] = w[j]; }
    }
    results[60] = f32(retries);
    results[61] = scale;
    results[62] = f32(updates);
    results[63] = 0.0;
}
