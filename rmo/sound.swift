// One independent window of mono Float32 PCM in, one reaction byte out.
// No microphone or files. Labels stay inside this process.
import AVFoundation
import SoundAnalysis

let context = CommandLine.arguments.contains("--context")

final class Result: NSObject, SNResultsObserving {
    let done = DispatchSemaphore(value: 0)
    var react = false
    var evidence: UInt8 = 0
    func request(_ request: SNRequest, didProduce result: SNResult) {
        guard let top = (result as? SNClassificationResult)?.classifications.first else { return }
        if context {
            guard top.confidence >= 0.90 else { return }
            switch top.identifier {
            case "speech": evidence = 1
            case "music", "singing", "choir_singing": evidence = 2
            case "laughter", "baby_laughter", "snicker", "belly_laugh", "chuckle_chortle",
                 "cough", "sneeze", "clapping", "applause", "knock", "door", "door_bell", "door_slam",
                 "dishes_pots_pans", "water_tap_faucet", "vacuum_cleaner", "glass_clink":
                evidence = 3
            default: break
            }
            return
        }
        switch top.identifier {
        case "knock": react = top.confidence >= 0.99  // footsteps sometimes resemble knocks
        case "door_bell", "telephone_bell_ringing", "cat_meow", "dog", "dog_bark",
             "bird_chirp_tweet", "crow_caw", "owl_hoot", "thunder", "clapping":
            react = top.confidence >= 0.90
        default: break
        }
    }
    func requestDidComplete(_ request: SNRequest) { done.signal() }
    func request(_ request: SNRequest, didFailWithError error: Error) { exit(1) }
}

let format = AVAudioFormat(standardFormatWithSampleRate: 16000, channels: 1)!
guard let request = try? SNClassifySoundRequest(classifierIdentifier: .version1) else { exit(1) }
request.windowDuration = CMTime(seconds: 1, preferredTimescale: 16000)
request.overlapFactor = 0
let frames: AVAudioFrameCount = 16384
let input = FileHandle.standardInput
while true {
    autoreleasepool {
        let data = input.readData(ofLength: Int(frames) * 4)
        guard data.count == Int(frames) * 4 else { exit(0) }
        let buffer = AVAudioPCMBuffer(pcmFormat: format, frameCapacity: frames)!
        buffer.frameLength = frames
        data.copyBytes(to: UnsafeMutableRawBufferPointer(start: buffer.floatChannelData![0], count: data.count))
        let analyzer = SNAudioStreamAnalyzer(format: format)
        let result = Result()
        do { try analyzer.add(request, withObserver: result) } catch { exit(1) }
        analyzer.analyze(buffer, atAudioFramePosition: 0)
        analyzer.completeAnalysis()
        guard result.done.wait(timeout: .now() + 2) == .success else { exit(1) }
        FileHandle.standardOutput.write(Data([context ? result.evidence : (result.react ? 1 : 0)]))
    }
}
