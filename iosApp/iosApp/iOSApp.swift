import SwiftUI
import ComposeApp

@main
@MainActor
struct iOSApp: App {
    @UIApplicationDelegateAdaptor(OrientationLockAppDelegate.self) private var appDelegate
    @StateObject private var streamGram = StreamGramHost.shared
    @Environment(\.scenePhase) private var scenePhase

    init() { StreamGramIntegration.configure() }

    var body: some Scene {
        WindowGroup {
            ContentView()
                .preferredColorScheme(.dark)
                .sheet(isPresented: $streamGram.showSetup) { StreamGramSetupSheet() }
                .sheet(isPresented: $streamGram.showNotices) { StreamGramNoticesSheet() }
                .onChange(of: scenePhase) { phase in
                    if phase == .active { streamGram.foreground() }
                    else if phase == .background { streamGram.background() }
                }
                .onOpenURL { url in
                    AppUrlBridgeKt.handleAppUrl(url: url.absoluteString)
                }
        }
    }
}
