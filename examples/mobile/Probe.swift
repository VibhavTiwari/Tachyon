import SwiftUI

// ARM64 device objects have no arguments and return an exit status in w0.
// Swift names omit the leading underscore added by the Mach-O toolchain.
@_silgen_name("pass") private func runSuccess() -> Int32
@_silgen_name("fail") private func runOverflow() -> Int32

@main
struct ProbeApp: App {
    private let result: String

    init() {
        let first = runSuccess()
        let error = runOverflow()
        let second = runSuccess()
        let verdict = first == 0 && error == 1 && second == 0 ? "Passed" : "Failed"
        result = "\(verdict)\n\nFactorial   \(first)\nOverflow   \(error)\nRetry   \(second)"
    }

    var body: some Scene {
        WindowGroup {
            VStack(alignment: .leading, spacing: 16) {
                Text("Tachyon").font(.largeTitle.bold())
                Text(result).font(.body.monospacedDigit())
                Text("Expected exit codes 0, 1, 0").foregroundColor(.secondary)
            }.padding()
        }
    }
}
