// swift-tools-version: 5.9
import PackageDescription

let package = Package(
    name: "SprayCan",
    platforms: [.macOS(.v14)],
    products: [.library(name: "SprayCanCore", targets: ["SprayCanCore"]),
               .library(name: "SprayCanWhisper", targets: ["SprayCanWhisper"]),
               .executable(name: "SprayCan", targets: ["SprayCanApp"])],
    // WhisperKit runs the optional Whisper dictation engine; it is the only dependency and is pinned exactly.
    dependencies: [.package(url: "https://github.com/argmaxinc/WhisperKit", exact: "0.18.0")],
    targets: [.target(name: "SprayCanCore"),
              .target(name: "SprayCanWhisper", dependencies: ["SprayCanCore", .product(name: "WhisperKit", package: "WhisperKit")]),
              .executableTarget(name: "SprayCanApp", dependencies: ["SprayCanCore", "SprayCanWhisper"]),
              .testTarget(name: "SprayCanCoreTests", dependencies: ["SprayCanCore"])])
