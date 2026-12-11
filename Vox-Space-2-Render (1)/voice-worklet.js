class VoxPCM extends AudioWorkletProcessor {
  constructor(){super();this.sum=0;this.count=0;this.phase=0;this.buffer=new Int16Array(3200);this.index=0;}
  process(inputs){const input=inputs[0]?.[0];if(!input)return true;for(const sample of input){this.sum+=sample;this.count++;this.phase+=16000;if(this.phase>=sampleRate){this.phase-=sampleRate;const value=Math.max(-1,Math.min(1,this.sum/this.count));this.buffer[this.index++]=Math.round(value*(value<0?32768:32767));this.sum=0;this.count=0;if(this.index===3200){const bytes=new ArrayBuffer(6400),view=new DataView(bytes);for(let i=0;i<3200;i++)view.setInt16(i*2,this.buffer[i],true);this.port.postMessage(bytes,[bytes]);this.index=0;}}}return true;}
}
registerProcessor('vox-pcm',VoxPCM);
