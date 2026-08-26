from .RLMeasurement_2 import RLMeasurement2

class DecodeBin:
    def __init__(self):
        pass

    def load_bin_file(self, bin_file_path):
        file_path = bin_file_path # +'.bin'
        file = open(file_path, 'rb')
        bytes_ = file.read()
        return bytes_

    def decode_file_frames(self, measurement):
        """!@brief Decode audio, accelerometer, and temperature frames
        
        @param measurement Measurement bytes
        @return header Measurement header
        @return audio_measurement_frames Full audio measurement in float format
        @return accel_measurement_frames Full accel measurement in float format
        @return temp_measurement_frames Full temperature measurement in float format
        """
        
        header = measurement.decode_header()
        audio_measurement_frames = measurement.decode_audio_frames(
                                                        header["meas_type"], 
                                                        header["frames_dsp_len"])
        accel_measurement_frames= measurement.decode_accel_frames(
                                                header["frames_accel_len"], 
                                                header["frames_accel_offset"])
        if accel_measurement_frames == "Acceleration emtpy":
            return "Acceleration emtpy"
        temp_measurement_frames = measurement.decode_temp_frames(
                                                header["frames_temp_len"], 
                                                header["frames_temp_offset"])
        return header, audio_measurement_frames, accel_measurement_frames, temp_measurement_frames


    def get_matrices(self, measurement, audio_measurement_frames, 
                    accel_measurement_frames, temp_measurement_frames):
        """!@brief Decode audio, accelerometer, and temperature frames
        
        @param measurement Measurement bytes
        @param audio_measurement_frames Full audio measurement in float format
        @param accel_measurement_frames Full accel measurement in float format
        @param temp_measurement_frames Full temperature measurement in float format
        @return microphone_0 Microphone 0 measurement by arrays
        @return microphone_1 Microphone 1 measurement by arrays
        @return microphone_2 Microphone 2 measurement by arrays
        """
        microphone_0, microphone_1, microphone_2 = measurement.pre_process_matrices(
                                                        audio_measurement_frames)
        matrix_accel = measurement.pre_process_accel(accel_measurement_frames)
        matrix_temp = measurement.pre_process_temp(temp_measurement_frames)/10
        
        return  microphone_0, microphone_1, microphone_2, matrix_accel, matrix_temp

    def matrix_dsp(self, microphone_0, microphone_1, microphone_2):
        microphone_0 = 100*(microphone_0-1)
        microphone_1 = 100*(microphone_1-1)
        microphone_2 = 100*(microphone_2-1)
        return [microphone_0, microphone_1, microphone_2]

    def decode(self, bin_file_path):
        measurement = RLMeasurement2(self.load_bin_file(bin_file_path))
        header, audio_measurement_frames, accel_measurement_frames, temp_measurement_frames = self.decode_file_frames(measurement)
        microphone_0,microphone_1, microphone_2, matrix_accel, matrix_temp = self.get_matrices(measurement, audio_measurement_frames, accel_measurement_frames, temp_measurement_frames)
        matrix = self.matrix_dsp(microphone_0, microphone_1, microphone_2) 

        decoded_measurement = {
            "header": header,
            "sound_matrix": matrix,
            "accel_matrix": matrix_accel,
            "temperature": temp_measurement_frames
        }

        return decoded_measurement