import ComposeApp
import Foundation
import SwiftUI
import WebKit

@MainActor
enum StreamGramIntegration {
    private static var configured = false
    static func configure() {
        guard !configured else { return }
        configured = true
        EmbeddedStreamGramRegistry.shared.register(nativeBridge: StreamGramNativeBridge())
        let host = StreamGramHost.shared
        host.onUpdate = {
            let accountsData = (try? JSONSerialization.data(withJSONObject: host.accounts)) ?? Data("[]".utf8)
            EmbeddedStreamGramRegistry.shared.publish(
                enabled: host.enabled, useAddon: host.useAddon, lanEnabled: host.lanEnabled,
                phase: host.status, version: host.bundledVersion, diagnostics: host.diagnostics,
                error: host.failure, addonStatus: host.addonStatus,
                accountsJson: String(data: accountsData, encoding: .utf8) ?? "[]",
                selectedAccount: host.selectedAccount, manifestUrl: host.manifestURL)
        }
        host.onUpdate?()
        if host.enabled { host.start() }
    }
}

private final class StreamGramNativeBridge: NSObject, EmbeddedStreamGramNativeBridge {
    func setEnabled(enabled: Bool) { Task { @MainActor in
        if enabled { StreamGramHost.shared.start() } else { StreamGramHost.shared.stop() }
    } }
    func setAddonEnabled(enabled: Bool) { Task { @MainActor in StreamGramHost.shared.setUseAddon(enabled) } }
    func setLanEnabled(enabled: Bool) { Task { @MainActor in StreamGramHost.shared.setLAN(enabled) } }
    func selectAccount(id: String) { Task { @MainActor in StreamGramHost.shared.selectAccount(id) } }
    func openSetup() { Task { @MainActor in StreamGramHost.shared.showSetup = true } }
    func openNotices() { Task { @MainActor in StreamGramHost.shared.showNotices = true } }
    func retry() { Task { @MainActor in
        if StreamGramHost.shared.status == "failed" { StreamGramHost.shared.start() }
        else { StreamGramHost.shared.foreground() }
    } }
}

struct StreamGramSetupSheet: View {
    @Environment(\.dismiss) private var dismiss
    var body: some View {
        NavigationStack {
            StreamGramWebView(url: StreamGramHost.shared.setupURL)
                .navigationTitle("StreamGram")
                .navigationBarTitleDisplayMode(.inline)
                .toolbar { Button("Done") { dismiss() } }
        }
    }
}

private struct StreamGramWebView: UIViewRepresentable {
    let url: URL
    func makeUIView(context: Context) -> WKWebView {
        let view = WKWebView()
        view.load(URLRequest(url: url))
        return view
    }
    func updateUIView(_ uiView: WKWebView, context: Context) {}
}

struct StreamGramNoticesSheet: View {
    @Environment(\.dismiss) private var dismiss
    private var notices: String {
        guard let root = Bundle.main.resourceURL?.appendingPathComponent("StreamGram") else { return "Notices unavailable." }
        return ["THIRD_PARTY_NOTICES.md", "server/LICENSE", "NODE_LICENSE", "licenses/consola-LICENSE", "licenses/tr46-LICENSE"]
            .compactMap { name in (try? String(contentsOf: root.appendingPathComponent(name), encoding: .utf8)).map { "\(name)\n\n\($0)" } }
            .joined(separator: "\n\n––––––––\n\n")
    }
    var body: some View {
        NavigationStack {
            ScrollView { Text(notices).font(.footnote).textSelection(.enabled).padding() }
                .navigationTitle("StreamGram licenses")
                .navigationBarTitleDisplayMode(.inline)
                .toolbar { Button("Done") { dismiss() } }
        }
    }
}
