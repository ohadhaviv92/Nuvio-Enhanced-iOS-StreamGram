import Foundation
import SwiftUI
import Darwin

/// One embedded Node instance per process, shared by the app and compatibility target.
@MainActor
final class StreamGramHost: ObservableObject {
    static let shared = StreamGramHost()
    @Published private(set) var status = "stopped"
    @Published private(set) var diagnostics = "StreamGram is stopped. Enable it to start the bundled server."
    @Published private(set) var failure: String?
    @Published private(set) var manifestAvailable = false
    @Published private(set) var enabled = UserDefaults.standard.bool(forKey: "StreamGram.enabled")
    @Published private(set) var useAddon = UserDefaults.standard.object(forKey: "StreamGram.useAddon") as? Bool ?? true
    @Published private(set) var lanEnabled = UserDefaults.standard.object(forKey: "StreamGram.lan") as? Bool ?? (Bundle.main.bundleIdentifier?.hasSuffix(".poc") == true)
    @Published var showSetup = false
    @Published var showNotices = false
    let bundledVersion: String = {
        guard let url = Bundle.main.url(forResource: "versions", withExtension: "json", subdirectory: "StreamGram"),
              let data = try? Data(contentsOf: url),
              let json = try? JSONSerialization.jsonObject(with: data) as? [String: Any],
              let server = json["streamgram"] as? [String: Any],
              let version = server["version"] as? String else { return "Unavailable" }
        return version
    }()
    private(set) var manifestURL: String?
    private(set) var addonStatus = "no-account"
    private(set) var accounts: [[String: String]] = []
    private(set) var selectedAccount = UserDefaults.standard.string(forKey: "StreamGram.account") ?? ""
    var onUpdate: (() -> Void)?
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
        enabled = true
        UserDefaults.standard.set(true, forKey: "StreamGram.enabled")
        defer { onUpdate?() }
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
            setenv("NUVIO_SG_LAN", lanEnabled ? "1" : "0", 1)
            setenv("STREAMGRAM_ADDON_ACCOUNT_TOKEN", selectedAccount, 1)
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
                    StreamGramHost.shared.onUpdate?()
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
        enabled = false
        UserDefaults.standard.set(false, forKey: "StreamGram.enabled")
        wantsRunning = false
        manifestURL = nil
        if launched { status = "stopping"; send("stop") }
        onUpdate?()
    }

    func setUseAddon(_ value: Bool) {
        useAddon = value
        UserDefaults.standard.set(value, forKey: "StreamGram.useAddon")
        onUpdate?()
    }

    func setLAN(_ value: Bool) {
        lanEnabled = value
        UserDefaults.standard.set(value, forKey: "StreamGram.lan")
        if launched && enabled { status = "starting"; send("setLan", values: ["lan": value]) }
        onUpdate?()
    }

    func selectAccount(_ id: String) {
        guard accounts.contains(where: { $0["id"] == id }) else { return }
        selectedAccount = id
        UserDefaults.standard.set(id, forKey: "StreamGram.account")
        if launched && enabled { status = "starting"; send("setAccount", values: ["account": id]) }
        onUpdate?()
    }

    func foreground() {
        if wantsRunning && launched { send("wake") }
        else if enabled && !launched { start() }
    }

    func background() {
        // StreamGram persists config synchronously. Do not claim a background task/audio mode.
        // iOS may freeze both Node and its sockets; wake probes/recreates the Nest application.
        refresh()
    }

    private func send(_ action: String, values: [String: Any] = [:]) {
        guard let home = dataDirectory else { return }
        do {
            var command = values
            command["id"] = UUID().uuidString
            command["action"] = action
            let data = try JSONSerialization.data(withJSONObject: command)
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
        addonStatus = state.addonStatus ?? "no-account"
        manifestURL = nil
        if status == "running", manifestAvailable,
           let export = try? Data(contentsOf: home.appendingPathComponent("addon.json")),
           let object = try? JSONSerialization.jsonObject(with: export) as? [String: Any],
           let raw = object["manifestUrl"] as? String,
           let original = URLComponents(string: raw) {
            let parts = original.path.split(separator: "/")
            if parts.count == 2 && parts.last == "manifest.json" {
                var local = URLComponents()
                local.scheme = "http"
                local.host = "127.0.0.1"
                local.port = 8770
                local.percentEncodedPath = original.percentEncodedPath
                manifestURL = local.string
            }
        }
        if let config = try? Data(contentsOf: home.appendingPathComponent("data/config.json")),
           let object = try? JSONSerialization.jsonObject(with: config) as? [String: Any],
           let users = object["users"] as? [String: [String: Any]] {
            accounts = users.keys.sorted().enumerated().map { index, id in
                let name = users[id]?["name"] as? String ?? ""
                let phone = users[id]?["phone"] as? String ?? ""
                let label = !name.isEmpty ? name : !phone.isEmpty ? "Telegram •••\(phone.suffix(4))" : "Account \(index + 1)"
                return ["id": id, "label": label]
            }
        }
        var lines = ["StreamGram \(state.version ?? "unknown") · Node \(state.node ?? "unknown")"]
        if let seconds = state.startupSeconds { lines.append("Startup: \(seconds) seconds") }
        if let memory = state.rssMiB { lines.append("Process RSS: \(memory) MiB (includes the app)") }
        if let crypto = state.crypto { lines.append("AES: \(crypto.status) · IGE \(crypto.igeMiBPerSecond) MiB/s") }
        lines.append("Addon: \(state.addonStatus ?? "no-account")")
        if let events = try? String(contentsOf: home.appendingPathComponent("events.log"), encoding: .utf8) {
            lines.append(contentsOf: events.split(separator: "\n").suffix(12).map(String.init))
        }
        diagnostics = lines.joined(separator: "\n")
        onUpdate?()
    }

    private enum HostError: LocalizedError {
        case missingResources, missingRuntime
        var errorDescription: String? {
            switch self {
            case .missingResources: return "Bundled StreamGram is missing. Reinstall the complete Nuvio StreamGram IPA."
            case .missingRuntime: return "The bundled server runtime could not load. Reinstall the complete Nuvio StreamGram IPA."
            }
        }
    }
}
