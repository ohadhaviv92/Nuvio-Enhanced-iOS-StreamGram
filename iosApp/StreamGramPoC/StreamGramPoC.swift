import SwiftUI
import WebKit

@main
struct StreamGramPoC: App {
    @StateObject private var host = StreamGramHost.shared
    @Environment(\.scenePhase) private var phase
    @State private var showSetup = false

    var body: some Scene {
        WindowGroup {
            NavigationStack {
                Form {
                    Section("iOS compatibility test") {
                        LabeledContent("Server", value: host.status)
                        Text(host.diagnostics).font(.footnote.monospaced()).textSelection(.enabled)
                        if let failure = host.failure { Text(failure).foregroundStyle(.red) }
                        Button("Start test") { host.start() }
                            .disabled(host.status == "running" || host.status == "starting" || host.status == "stopping")
                        Button("Stop test") { host.stop() }
                            .disabled(host.status != "running")
                        Button("Open bundled setup") { showSetup = true }
                            .disabled(host.status != "running")
                    }
                    Section("Validation") {
                        Text("Complete Telegram setup, verify the addon manifest, then leave and reopen this app. The session should remain connected.")
                        Text("For the LAN test, open http://<iPhone Wi-Fi address>:8770 on another device. Use the local address above for Nuvio playback.")
                        Text("Hosting is available while this app is active. iOS may suspend it in the background.")
                    }
                }
                .navigationTitle("StreamGram PoC")
                .sheet(isPresented: $showSetup) {
                    NavigationStack {
                        SetupWebView(url: host.setupURL)
                            .navigationTitle("StreamGram setup")
                            .navigationBarTitleDisplayMode(.inline)
                            .toolbar { Button("Done") { showSetup = false } }
                    }
                }
                .onChange(of: phase) { _, phase in
                    if phase == .active { host.foreground() }
                    else if phase == .background { host.background() }
                }
                .task {
                    if ProcessInfo.processInfo.arguments.contains("--streamgram-test") { host.start() }
                }
            }
        }
    }
}

private struct SetupWebView: UIViewRepresentable {
    let url: URL
    func makeUIView(context: Context) -> WKWebView {
        let view = WKWebView()
        view.load(URLRequest(url: url))
        return view
    }
    func updateUIView(_ uiView: WKWebView, context: Context) {}
}
