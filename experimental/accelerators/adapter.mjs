// Optional process boundary. No device code or external package is loaded
// by the Tachyon compiler. Names and shader sources are fixed by this driver.
import { execFileSync } from 'node:child_process'
import { readFileSync } from 'node:fs'
import { performance } from 'node:perf_hooks'
import { endianness } from 'node:os'

const [cpu, model, modelPath, backend, command, fallback, ...extra] = process.argv.slice(2)
const allow = fallback === '--allow-cpu'
const ensure = (ok, reason) => { if (!ok) throw Error(reason) }
const dataURL = new URL('../data/points.csv', import.meta.url)
const elapsed = (t) => +(performance.now() - t).toFixed(4)
const runNative = (exe, args, input) =>
  execFileSync(exe, args, { input, encoding: 'utf8', timeout: 30000, maxBuffer: 262144 }).trim()
const numbers = text => text.split('\n').map(v => {
  ensure(v.trim() && Number.isFinite(+v), 'Non-finite or missing result')
  return +v
})

function matrix(op, obj) {
  const dim = n => Number.isInteger(n) && n > 0 && n <= 64
  ensure(obj && typeof obj === 'object', 'Provide a matrix request')
  const {rows, inner, a} = obj
  ensure(dim(rows) && dim(inner), 'Use dimensions from 1 to 64')
  const multiply = op === 'matmul'
  const cols = multiply ? obj.cols : inner
  ensure(dim(cols), 'Check the column count')
  const keys = multiply ? ['rows', 'inner', 'cols', 'a', 'b'] : ['rows', 'inner', 'a']
  ensure(Object.keys(obj).every(k => keys.includes(k)), 'Unexpected matrix field')
  const cells = (input, n) => {
    ensure(Array.isArray(input) && input.length === n, 'Check the number of matrix cells')
    return input.map(v => {
      ensure(Number.isFinite(v) && Math.abs(v) <= 1000 && Math.round(v*1000)/1000 === v,
        'Use finite cells from -1000 through 1000 in thousandths')
      return Math.round(v*1000)
    })
  }
  const left = cells(a, rows*inner)
  const right = multiply ? cells(obj.b, inner*cols) : []
  const payload = [op, rows, inner, ...left]
  if (multiply) payload.push(cols, ...right)
  const fp = values => Float32Array.from(values, v => v/1000)
  return {
    op, rows, cols, count: rows*cols, wire: payload.join('\n')+'\n',
    buffers: [new Uint32Array([rows, inner, cols, +!multiply]), fp(left),
              multiply ? fp(right) : new Float32Array(1)],
    groups: [Math.ceil(cols/8), Math.ceil(rows/8)],
    shape: op === 'transpose' ? [inner, rows] : [rows, cols]
  }
}

function trainRequest() {
  const csv = readFileSync(dataURL, 'utf8')
  const lines = csv.trim().split(/\r?\n/)
  ensure(lines.shift() === 'x,y,target' && lines.length === 121, 'Unexpected training fixture')
  const rows = lines.map(line => {
    ensure(/^-?\d+,-?\d+,-?\d+$/.test(line), 'Malformed training example')
    const row = line.split(',').map(Number)
    ensure(row.every((v,i) => Math.abs(v) <= (i === 2 ? 50 : 10)), 'Training value out of range')
    return row
  })
  const scale = 1048576
  let seed = 42
  const w = Float32Array.from({length: 6}, () => {
    seed = (Math.imul(seed,1664525) + 1013904223) >>> 0
    return (250 + (seed >>> 8) % 500)/1000
  })
  return {
    op:'train', csv, rows, count:64, groups:[1,1],
    wire: ['train',scale,...rows.flat()].join('\n')+'\n',
    deviceInputs() {
      ensure(typeof Float16Array !== 'undefined', 'GPU training requires Float16Array')
      // One padding element keeps the buffer size a multiple of four.
      const data = new Float16Array(364)
      data.set(rows.flat().map(v => Math.fround(v/10)))
      return [new Uint32Array([scale]), data, w]
    }
  }
}

async function select(training) {
  if (backend === 'cpu') return null
  ensure(endianness() === 'LE', 'This device path needs little-endian input')
  const metal = backend === 'metal'
  if (metal) {
    ensure(process.platform === 'darwin' && process.arch === 'arm64', 'Metal requires Apple Silicon')
    const chip = execFileSync('/usr/sbin/sysctl',['-n','machdep.cpu.brand_string'],{encoding:'utf8'}).trim()
    ensure(/^Apple M5\b/.test(chip), 'Select a Mac with an Apple M5')
  }
  const {create, globals} = await import('webgpu')
  const api = metal ? 'metal' : 'vulkan'
  const gpu = create(['backend='+api, 'adapter=' + (metal ? 'Apple M5' : 'NVIDIA')])
  const adapter = await gpu.requestAdapter({powerPreference:'high-performance'})
  ensure(adapter && adapter.info && !adapter.info.isFallbackAdapter && !adapter.isFallbackAdapter,
    'A matching physical GPU is required')
  const info = adapter.info
  const identity = [info.vendor, info.architecture, info.device, info.description].join(' ').trim()
  ensure((metal ? /apple/i : /nvidia/i).test(identity) && !/swiftshader|llvmpipe|software/i.test(identity),
    'The adapter vendor could not be verified')
  if (training) {
    ensure(adapter.features.has('shader-f16'), 'GPU lacks shader-f16')
    ensure(typeof Float16Array !== 'undefined', 'GPU training requires Float16Array')
  }
  const device = await adapter.requestDevice({requiredFeatures: training ? ['shader-f16'] : []})
  return {device, gpu, globals, api, identity}
}

async function dispatch(ctx, req) {
  const {device, globals, identity, api} = ctx
  const {GPUBufferUsage: U, GPUMapMode: M} = globals
  const training = req.op === 'train'
  const code = readFileSync(new URL(training ? 'train.wgsl' : 'math.wgsl', import.meta.url),'utf8')
  const allocated = []
  let bytes = 0
  function reserve(size, usage) {
    const buf = device.createBuffer({size, usage})
    bytes += size
    allocated.push(buf)
    return buf
  }
  device.pushErrorScope('internal')
  device.pushErrorScope('out-of-memory')
  device.pushErrorScope('validation')
  let result
  try {
    const module = device.createShaderModule({code})
    const pipeline = await device.createComputePipelineAsync({
      layout:'auto', compute:{module,entryPoint:'run'}
    })
    const payloads = training ? req.deviceInputs() : req.buffers
    const start = performance.now()
    const inputs = payloads.map(src => {
      const b = reserve(src.byteLength,U.STORAGE|U.COPY_DST)
      device.queue.writeBuffer(b,0,src.buffer,src.byteOffset,src.byteLength)
      return b
    })
    const size = req.count*4
    const out = reserve(size,U.STORAGE|U.COPY_SRC)
    const copy = reserve(size,U.MAP_READ|U.COPY_DST)
    const group = device.createBindGroup({
      layout: pipeline.getBindGroupLayout(0),
      entries:[...inputs,out].map((buffer,binding) => ({binding,resource:{buffer}}))
    })
    await device.queue.onSubmittedWorkDone()
    const uploadMs = elapsed(start)
    const kernel = performance.now()
    const encoder = device.createCommandEncoder()
    const pass = encoder.beginComputePass()
    pass.setPipeline(pipeline)
    pass.setBindGroup(0,group)
    pass.dispatchWorkgroups(...req.groups)
    pass.end()
    device.queue.submit([encoder.finish()])
    await device.queue.onSubmittedWorkDone()
    const computeMs = elapsed(kernel)
    const download = performance.now()
    const reader = device.createCommandEncoder()
    reader.copyBufferToBuffer(out,0,copy,0,size)
    device.queue.submit([reader.finish()])
    await copy.mapAsync(M.READ)
    const values = Array.from(new Float32Array(copy.getMappedRange()))
    copy.unmap()
    const downloadMs = elapsed(download)
    ensure(values.every(Number.isFinite), 'Non-finite GPU result')
    result = {values, api, identity, bytes, uploadMs, computeMs, downloadMs, totalMs:elapsed(start)}
  } finally {
    for (const buffer of allocated) buffer.destroy()
    const faults = await Promise.all([device.popErrorScope(),device.popErrorScope(),device.popErrorScope()])
    for (const fault of faults) if (fault) throw Error(fault.message)
  }
  return result
}

function score(req, values) {
  const predict = (x,y) => Math.max(0,x*values[0]+y*values[1])*values[4] +
                           Math.max(0,x*values[2]+y*values[3])*values[5]
  const held = req.rows.filter((_,i)=>i%5===0)
  const mse = held.reduce((sum,[x,y,t])=>sum+(predict(x,y)-t)**2,0)/held.length
  return {mse, prediction:predict(2,3)}
}

function trajectory(req,weights) {
  ensure(weights.length===60 && weights.every(x=>Number.isFinite(x) && Math.abs(x)<=1000),
    'Invalid epoch weights')
  return Array.from({length:10},(_,i)=>score(req,weights.slice(i*6,i*6+6)).mse)
}

function assess(req, result, ref) {
  const [retries,scale,updates,status=0] = result.slice(60)
  ensure((result.length===63 || result.length===64) && status===0 && updates===960 &&
    Number.isInteger(retries) && retries>0 && retries<=20 && scale===1048576/(2**retries) &&
    result.slice(0,6).every(x=>Number.isFinite(x) && Math.abs(x)<=1000), 'Mixed precision update failed')
  const epochs = trajectory(req,result.slice(0,60))
  const metrics = score(req,result.slice(54,60))
  ensure(metrics.mse < 0.001 && metrics.mse < ref.baseline && Math.abs(metrics.prediction-ref.prediction)<0.02,
    'Held-out error or prediction exceeded tolerance')
  return {...metrics,retries,scale,updates,epochs}
}

async function evaluate(req) {
  const training = req.op==='train'
  let reason = null
  let ctx = null
  if (backend !== 'cpu') {
    try {
      ensure(req.op!=='transpose','Transpose is unsupported on this GPU path')
      ctx = await select(training)
    } catch (e) {
      if (!allow) throw e
      reason = e.message
    }
  }
  try {
    const started = performance.now()
    const expected = numbers(runNative(cpu,[],req.wire))
    const cpuMs = elapsed(started)
    ensure(expected.length===req.count-(training?1:0), 'Incomplete native response')
    const result = {op:req.op, requested:backend, executed:ctx ? backend : 'cpu', reason, cpuMs}
    if (training) {
      const fullStart = performance.now()
      const lines = runNative(model,['train','42',modelPath],req.csv).split('\n')
      ensure(lines[1]==='Mean squared error' && lines[3]==='Training mean baseline' &&
        lines[5]==='Prediction for 2,3','Unexpected native model metrics')
      const ref = {mse:+lines[2],baseline:+lines[4],prediction:+lines[6],ms:elapsed(fullStart)}
      ensure(ref.mse>=0 && ref.mse < ref.baseline && Number.isFinite(ref.baseline), 'Invalid reference model')
      const curve = numbers(runNative(cpu,[],['curve',...req.rows.flat()].join('\n')+'\n'))
      ref.epochs = trajectory(req,curve)
      ensure(ref.epochs[9] < 0.001, 'CPU curve did not converge')
      result.float64 = ref
      result.mixedCpu = assess(req,expected,ref)
      result.float64LogicalBytes = (121*3+6)*8
      result.mixedLogicalBytes = 121*3*2+6*4
      if (ctx) {
        const {values,...timing} = await dispatch(ctx,req)
        result.device = {...assess(req,values,ref),...timing}
      }
    } else {
      result.shape = req.shape
      result.values = expected
      if (ctx) {
        const {values,...timing} = await dispatch(ctx,req)
        ensure(values.length===expected.length, 'Wrong number of output cells')
        let maxError = 0
        for (let i=0;i<values.length;i++) {
          const delta = Math.abs(values[i]-expected[i])
          ensure(delta<=1e-5+1e-5*Math.abs(expected[i]), 'Cell '+i+' exceeded the Float32 error limit')
          maxError = Math.max(maxError,delta)
        }
        result.values = values
        result.device = {...timing,maxError}
      }
    }
    console.log(JSON.stringify(result))
  } finally {
    if (ctx) ctx.device.destroy()
  }
}

async function main() {
  ensure(['metal','nvidia','cpu'].includes(backend) && ['matmul','relu','transpose','train','check'].includes(command)
    && (!fallback || allow) && !extra.length,'Choose cpu, metal or nvidia and an operation')
  if (command==='train') return evaluate(trainRequest())
  if (command==='check') {
    ensure(!allow, 'Acceptance checks forbid fallback')
    await evaluate(matrix('matmul',{rows:2,inner:3,cols:2,a:[1,2,3,4,5,6],b:[1,2,3,4,5,6]}))
    await evaluate(matrix('relu',{rows:1,inner:5,a:[-2,0,0.25,1,2]}))
    return evaluate(trainRequest())
  }
  const chunks = []
  let length = 0
  for await (const chunk of process.stdin) {
    length += chunk.byteLength
    ensure(length<=131072,'Request exceeds 128 KiB')
    chunks.push(chunk)
  }
  await evaluate(matrix(command,JSON.parse(Buffer.concat(chunks).toString('utf8'))))
}
main().catch(e => { console.error(e.message); process.exitCode=1 })
