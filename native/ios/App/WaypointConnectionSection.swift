import SwiftUI
import UIKit

/// App-only connection UI; no account credentials, private reminder content or
/// fabricated progress. A local grant and a fresh Reminders aggregate are separate.
@MainActor
struct WaypointConnectionSection: View {
    @Binding var snapshot: SnapshotRead
    @State private var client = WaypointAPIClient()
    @State private var authorized = false
    @State private var working = false
    @State private var message = ""

    var body: some View {
        VStack(alignment: .leading, spacing: 10) {
            Text("Connect to Waypoint").font(.headline)
            if !client.isConfigured {
                Label("Server sign-in not ready", systemImage: "exclamationmark.circle")
                    .font(.subheadline.weight(.semibold))
                    .foregroundStyle(.secondary)
                Text("The private Waypoint sign-in needs to be enrolled before this app can connect. Your widget will continue to use only verified local data.")
                    .font(.subheadline).foregroundStyle(.secondary)
            } else if authorized {
                Label("Signed in to Waypoint", systemImage: "person.crop.circle.badge.checkmark")
                    .font(.subheadline.weight(.semibold))
                Text("A sign-in alone does not mean Reminders data is available.")
                    .font(.subheadline).foregroundStyle(.secondary)
            } else {
                Label("Not signed in", systemImage: "person.crop.circle")
                    .font(.subheadline.weight(.semibold))
                Text("Sign in through the private Waypoint server. This app will never ask for your GitHub or Apple password.")
                    .font(.subheadline).foregroundStyle(.secondary)
            }
            Label(snapshot.expires != nil ? "Reminders totals available on this device" : "No fresh Reminders totals",
                  systemImage: snapshot.expires != nil ? "checkmark.circle" : "minus.circle")
                .font(.caption).foregroundStyle(.secondary)
                .accessibilityIdentifier("waypoint-reminders-status")

            Button {
                Task { await connect() }
            } label: {
                Label(authorized ? "Reconnect to Waypoint" : "Connect to Waypoint",
                      systemImage: "person.crop.circle.badge.plus")
            }
            .buttonStyle(.borderedProminent)
            .disabled(!client.isConfigured || working)
            .accessibilityIdentifier("waypoint-connect")
            .accessibilityHint(client.isConfigured ? "Opens the secure sign-in session." : "Private server enrollment is required.")

            if client.isConfigured {
                Text("Share only today's aggregate counts and streak with the Home Screen widget. No titles, notes, passwords or tokens are shared.")
                    .font(.caption).foregroundStyle(.secondary)
                Button("Share totals and refresh widget") { Task { await shareTotals() } }
                    .buttonStyle(.bordered)
                    .disabled(!authorized || working)
                Button("Sign out and clear widget data", role: .destructive) { Task { await signOut() } }
                    .buttonStyle(.bordered)
                    .disabled(working)
            }
            if working { ProgressView().accessibilityLabel("Connection in progress") }
            if !message.isEmpty { Text(message).font(.caption).foregroundStyle(.secondary) }
        }
        .onAppear {
            authorized = client.hasUsableSession()
            snapshot = WidgetStore.read()
        }
    }
    private var foregroundWindow: UIWindow? {
        UIApplication.shared.connectedScenes.compactMap { $0 as? UIWindowScene }
            .first(where: { $0.activationState == .foregroundActive })?.windows.first(where: { $0.isKeyWindow })
    }
    private func connect() async {
        guard client.isConfigured, !working, let window = foregroundWindow else {
            message = "Sign-in is not available yet."; return
        }
        working = true; message = ""; defer { working = false }
        do {
            try await client.connect(presentationAnchor: window)
            authorized = client.hasUsableSession()
            message = authorized ? "Signed in. Share totals separately to update your widget." : "Sign-in did not complete."
        } catch {
            authorized = client.hasUsableSession()
            message = "Sign-in did not complete. Try again when the private server is ready."
        }
    }
    private func shareTotals() async {
        guard authorized, !working else { return }
        working = true; message = ""; defer { working = false; snapshot = WidgetStore.read(); authorized = client.hasUsableSession() }
        do {
            let result = try await client.refreshWidget(shareApproved: true)
            message = result.availability == "ready" ? "Verified totals shared with the widget." : "No fresh Reminders totals are available."
        } catch { message = "Could not update the widget. Check the server connection and app access." }
    }
    private func signOut() async {
        guard !working else { return }
        working = true; message = ""; defer { working = false; snapshot = WidgetStore.read(); authorized = client.hasUsableSession() }
        do {
            let revoked = try await client.signOut()
            message = revoked ? "Signed out and cleared widget data." : "Local connection cleared. Server sign-out could not be confirmed."
        } catch { message = "Sign-out could not be fully verified. Please try again." }
    }
}
