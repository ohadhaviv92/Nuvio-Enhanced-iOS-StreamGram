import Foundation
import SwiftUI
import Darwin

/// Compatibility harness only. Production integration waits for the real-device gate.
@MainActor
final class StreamGramHost: ObservableObject {
    static let shared = StreamGramHost()
    @Published private(set) var status = "stopped"
    @Published private(set) var diagnostics = "Ready for the compatibility test."
    @Published private(set) var failure: String?
    @Published private(set) var manifestAvailable = false
    let setupURL = URL(string: "http://127.0.0.1:8770/")!
    private var launched = false
    private var wantsRunning = false
    private var timer: Timer?
    private var dataDirectory: URL?

    private struct State: Decodable {
        var status: String
        var version: String?
        var node: String?
        var startupSeconds: Double?
        var rssMiB: Int?
        var error: String?
        var manifestAvailable: Bool?
        var addonStatus: String?
        var crypto: Crypto?
        struct Crypto: Decodable { var status: String; var igeMiBPerSecond: Int }
    }

    func start() {
        wantsRunning = true
        if launched {
            if status == "failed" { failure = "Close and reopen the app to retry runtime initialization." }
            else { send("start") }
            return
        }
        do {
            let support = try FileManager.default.url(for: .applicationSupportDirectory, in: .userDomainMask, appropriateFor: nil, create: true)
            let home = support.appendingPathComponent("StreamGram", isDirectory: true)
            try FileManager.default.createDirectory(at: home, withIntermediateDirectories: true, attributes: [.protectionKey: FileProtectionType.completeUntilFirstUserAuthentication])
            dataDirectory = home
            // Ignore state/commands left by the previous process; sessions stay in data/.
            for name in ["state.json", "command.json", "addon.json"] {
                try? FileManager.default.removeItem(at: home.appendingPathComponent(name))
            }
            guard let script = Bundle.main.url(forResource: "bootstrap", withExtension: "cjs", subdirectory: "StreamGram"),
                  let frameworks = Bundle.main.privateFrameworksURL else {
                throw HostError.missingResources
            }
            let library = frameworks.appendingPathComponent("NodeMobile.framework/NodeMobile").path
            guard dlopen(library, RTLD_NOW | RTLD_GLOBAL) != nil,
                  let symbol = dlsym(UnsafeMutableRawPointer(bitPattern: -2), "node_start"),
                  NuvioNodeCryptoRegister() != 0 else { throw HostError.missingRuntime }
            typealias NodeStart = @convention(c) (Int32, UnsafeMutablePointer<UnsafeMutablePointer<CChar>?>?) -> Int32
            let run = unsafeBitCast(symbol, to: NodeStart.self)
            setenv("NUVIO_SG_DATA", home.path, 1)
            setenv("NUVIO_SG_LAN", "1", 1)
            launched = true // Node may only be initialized once per process.
            status = "starting"
            failure = nil
            let thread = Thread { [script] in
                // Node expects argv in one contiguous allocation and retains it until return.
                let args = ["node", "--max-old-space-size=256", script.path]
                let block = UnsafeMutablePointer<CChar>.allocate(capacity: args.reduce(0) { $0 + $1.utf8.count + 1 })
                let argv = UnsafeMutablePointer<UnsafeMutablePointer<CChar>?>.allocate(capacity: args.count + 1)
                var cursor = block
                for (index, argument) in args.enumerated() {
                    argv[index] = cursor
                    argument.withCString {
                        let count = strlen($0) + 1
                        cursor.update(from: $0, count: count)
                        cursor += count
                    }
                }
                argv[args.count] = nil
                let code = run(Int32(args.count), argv)
                argv.deallocate()
                block.deallocate()
                Task { @MainActor in
                    StreamGramHost.shared.timer?.invalidate()
                    StreamGramHost.shared.status = "failed"
                    StreamGramHost.shared.failure = "Node stopped (\(code)). Close and reopen the app to retry."
                }
            }
            thread.name = "StreamGram Node.js"
            thread.stackSize = 8 * 1024 * 1024
            thread.start()
            timer = Timer.scheduledTimer(withTimeInterval: 0.5, repeats: true) { _ in
                Task { @MainActor in StreamGramHost.shared.refresh() }
            }
        } catch {
            status = "failed"
            failure = error.localizedDescription
        }
    }

    func stop() {
        wantsRunning = false
        if launched { status = "stopping"; send("stop") }
    }

    func foreground() {
        if wantsRunning && launched { send("wake") }
    }

    func background() {
        // StreamGram persists config synchronously. Do not claim a background task/audio mode.
        // iOS may freeze both Node and its sockets; wake probes/recreates the Nest application.
        refresh()
    }

    private func send(_ action: String) {
        guard let home = dataDirectory else { return }
        do {
            let data = try JSONSerialization.data(withJSONObject: ["id": UUID().uuidString, "action": action])
            try data.write(to: home.appendingPathComponent("command.json"), options: .atomic)
        } catch { failure = "Cannot write the local server command. Check app storage." }
    }

    private func refresh() {
        guard let home = dataDirectory,
              let data = try? Data(contentsOf: home.appendingPathComponent("state.json")),
              let state = try? JSONDecoder().decode(State.self, from: data) else { return }
        status = state.status
        failure = state.error
        manifestAvailable = state.manifestAvailable ?? false
        var lines = ["StreamGram \(state.version ?? "unknown") · Node \(state.node ?? "unknown")"]
        if let seconds = state.startupSeconds { lines.append("Startup: \(seconds) seconds") }
        if let memory = state.rssMiB { lines.append("Process RSS: \(memory) MiB (includes the app)") }
        if let crypto = state.crypto { lines.append("AES: \(crypto.status) · IGE \(crypto.igeMiBPerSecond) MiB/s") }
        lines.append("Addon: \(state.addonStatus ?? "no-account")")
        diagnostics = lines.joined(separator: "\n")
    }

    private enum HostError: LocalizedError {
        case missingResources, missingRuntime
        var errorDescription: String? {
            switch self {
            case .missingResources: return "Bundled StreamGram is missing. Run scripts/prepare-streamgram.py and rebuild."
            case .missingRuntime: return "The iOS Node runtime or linked crypto bridge is missing. Rebuild the app with its embedded frameworks."
            }
        }
    }
}
