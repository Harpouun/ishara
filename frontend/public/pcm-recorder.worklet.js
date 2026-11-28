// Audio worklet for browsers whose MediaRecorder cannot produce webm or ogg (Safari).
// It copies each mono input block to the main thread, which encodes WAV when recording stops.
class PcmRecorder extends AudioWorkletProcessor {
  process(inputs) {
    const channel = inputs[0] && inputs[0][0];
    if (channel) this.port.postMessage(new Float32Array(channel));
    return true;
  }
}

registerProcessor("pcm-recorder", PcmRecorder);
