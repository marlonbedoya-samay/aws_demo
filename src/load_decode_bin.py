from .DecodeBin import DecodeBin
import numpy as np

def load_decode_bin(bin_file):

    try: 
        # Load data and decode
        decoder = DecodeBin()
        measurement = decoder.decode(bin_file)

        temp = np.array(measurement["temperature"]).reshape(1, -1)
        acc = np.array(measurement["accel_matrix"])
        sound = np.array(measurement["sound_matrix"])
        fs = int(measurement['header']['dsp_res'])

        internal_mic = sound[0,:,:]
        external_mic = sound[1,:,:]

        dt = 1 / fs
        n = internal_mic.shape[0]
        T = n*dt
        t = np.linspace(dt, T, n)

        return t, internal_mic, external_mic, acc, temp, fs

    except Exception as e:
        print('Error while loading or decoding data.')
        print(e)
