import numpy as np

class RLMeasurement2:

    RL_HEADER_SIZE_BYTES = 78 #Header size for any measurement.
    RL_MEASUREMENT_AUDIO_SIZE_BYTES = 128 #size of a single spectrogram row
    RL_BAND_COUNT = 10 #hardcoded audio bands

    RL_DATA_TYPE_SHORT = 1
    RL_DATA_TYPE_DETAILED = 2

    ACCEL_VALUES_SIZE = 3
    ACCEL_SIZE_BYTES = ACCEL_VALUES_SIZE * 2
    TEMP_VALUES_SIZE = 1
    TEMP_SIZE_BYTES = TEMP_VALUES_SIZE * 2

    def __init__(self, input):
        self.raw_data = input
        
    def find_limits(self, data):
        """!@brief Find the [min max] values of the float array
        """
        my_min = 0.0
        my_max = 0.0

        if data != None:  #compute if not null, if null, return zeros.
            for f in range(len(data)):
                for b in range(len(data[f])):
                    value = data[f][b]
                    if value > my_max: 
                        my_max = value
                    elif value < my_max:
                        my_min = value
        return [my_min, my_max]

    def convert_523_to_float(self, num):
        """!@brief Converts from uint 5.23 fixed point to float

        @param[in] num Number in uint 5.23 fixed point
        @return ff float number
        """
        ff = 0
        mm = 0
        fstart = 0.5
        sign  = 1.0

        #check the sign
        if num & 0x8000000:
            num = ~num + 1
            sign = -1.0

        #Get the exponent and mantissa
        mint = (num >> 23) & 0x1F
        frac = num & 0x007FFFFF

        #Compute the fractional amount
        for ii in range(22):
            mm = frac >> (22-ii)
            ff = ff + (mm & 0x1) * fstart
            fstart = fstart / 2
        
        ff = sign*(ff + mint)

        return ff
    
    
    def decode_slice_audio_frames(self, one_slice):
        """!@brief Converts frame from uint 5.23 fixed point to float

        @param[in] one_slice Frame of bytes
        @return [mTimeStamp, microphone_1, microphone_0, microphone_2] List with 
                timestamp and arrays
        """
        microphone_0 = []
        microphone_1 = []
        microphone_2 = []

        if len(one_slice) < self.RL_MEASUREMENT_AUDIO_SIZE_BYTES:
            print("Audio measurement", "array not long enough. " + len(one_slice))
            
        time_stamp = int.from_bytes(one_slice[:4], "big")
        reserved = int.from_bytes(one_slice[4:8], "big")

        current_byte = 8
        for _ in range(self.RL_BAND_COUNT):
            i0 = int.from_bytes(one_slice[current_byte:current_byte+4], "big")
            current_byte += 4
            f0 = self.convert_523_to_float(i0)

            i1 = int.from_bytes(one_slice[current_byte:current_byte+4], "big")
            current_byte += 4
            f1 = self.convert_523_to_float(i1)
            
            slice = one_slice[current_byte:current_byte+4]
            i2 = int.from_bytes(slice, "big")
            current_byte += 4
            f2 = self.convert_523_to_float(i2)
            #print(f2, i2, one_slice[currentByte:currentByte+4])

            microphone_0.append(f0)
            microphone_1.append(f1)
            microphone_2.append(f2)

        return [time_stamp, microphone_0, microphone_1, microphone_2]
    
    def decode_header(self):
        """!@brief Decodes header

        @return header Dictionary with header (integers)
        """
        if len(self.raw_data) < self.RL_HEADER_SIZE_BYTES:
            print("found %d of expected %d bytes", len(self.raw_data), 
                    self.RL_HEADER_SIZE_BYTES )
        
        header = {}
        header["data_version"] = int.from_bytes(self.raw_data[:2], "little")
        header["time_stamp_year"] = self.raw_data[2]
        header["time_stamp_month"] = self.raw_data[3]
        header["time_stamp_day"] = self.raw_data[4]
        header["time_stamp_hour"] = self.raw_data[5]
        header["time_stamp_min"] = self.raw_data[6]
        header["time_stamp_sec"] = self.raw_data[7]
        header["time_stamp_ms"] = int.from_bytes(self.raw_data[8:10], "little")
        header["device_command_version"] = int.from_bytes(self.raw_data[10:12], "little")
        header["meas_type"] = int.from_bytes(self.raw_data[12:14], "little")
        header["duration_sec"] = int.from_bytes(self.raw_data[14:16], "little")
        header["dsp_res"] = self.raw_data[16]
        header["accel_res"] = self.raw_data[17]
        header["temp_res"] = self.raw_data[18]
        header["reserved"] = self.raw_data[19]
        header["device_command_param_1"] = int.from_bytes(self.raw_data[20:22], "little")
        header["device_command_param_2"] = int.from_bytes(self.raw_data[22:24], "little")
        header["device_command_param_3"] = int.from_bytes(self.raw_data[24:26], "little")
        header["device_command_param_4"] = int.from_bytes(self.raw_data[26:28], "little")
        header["device_command_param_5"] = int.from_bytes(self.raw_data[28:30], "little")
        header["device_command_param_6"] = int.from_bytes(self.raw_data[30:32], "little")
        header["device_command_param_7"] = int.from_bytes(self.raw_data[32:34], "little")
        header["device_command_param_8"] = int.from_bytes(self.raw_data[34:36], "little")
        header["device_command_param_9"] = int.from_bytes(self.raw_data[36:38], "little")
        header["device_command_param_10"] = int.from_bytes(self.raw_data[38:40], "little")
        header["device_command_param_11"] = int.from_bytes(self.raw_data[40:42], "little")
        header["frames_dsp_offset"] = int.from_bytes(self.raw_data[42:46], "little")
        header["frames_dsp_len"] = int.from_bytes(self.raw_data[46:50], "little")
        header["frames_accel_offset"] = int.from_bytes(self.raw_data[50:54], "little")
        header["frames_accel_len"] = int.from_bytes(self.raw_data[54:58], "little")
        header["frames_temp_offset"] = int.from_bytes(self.raw_data[58:62], "little")
        header["frames_temp_len"] = int.from_bytes(self.raw_data[62:66], "little")

        return header

    def decode_audio_frames(self, data_type, frames_len):
        """!@brief Decodes all audio measurement frames

        @param[in] data_type Mesurement type
        @param[in] frames_len Mesurement length
        @return measurement_frames Full audio measurement in float format
        """
        measurement_frames = []
        if data_type == self.RL_DATA_TYPE_SHORT or \
                        data_type == self.RL_DATA_TYPE_DETAILED:
            #pick a slice of expected size.
            currentByte = self.RL_HEADER_SIZE_BYTES

            #logger.info(currentByte)#

            while (currentByte + self.RL_MEASUREMENT_AUDIO_SIZE_BYTES) <= frames_len:
                last_byte = currentByte + self.RL_MEASUREMENT_AUDIO_SIZE_BYTES
                one_slice = self.raw_data[currentByte:last_byte]
                #decode and store this
                measurement_frames.append(self.decode_slice_audio_frames(one_slice))
                currentByte = last_byte #update index
            print("Audio measurement", "Just added ", len(measurement_frames), 
                    " frames to measurement")
            
            #logger.info(currentByte)#
        else:
            print("Trying to decode as audio a data_type: ", data_type)
        return measurement_frames

    def decode_slice_data(self, one_slice, data_size):
        """!@brief Gives one mesurment row 

        @param[in] one_slice Frame of bytes
        @data_size[in] data_size Size of a single row
        @return [slice_data] List with one row of the array
        """
        slice_data = []

        if len(one_slice) < data_size:
            print("Data measurment", "array not long enough. " + len(one_slice))

        current_byte = 0
        for _ in range(data_size):
            f0 = int.from_bytes(one_slice[current_byte:current_byte+2], "little", signed=True)
            current_byte += 2

            slice_data.append(f0)

        return [slice_data]

    def decode_accel_frames(self, frames_len, frames_offset):
        """!@brief Decodes all accelerometer frames

        @param[in] data_type Mesurement type
        @param[in] frames_len Mesurement length
        @param[in] frames_offset Mesurement offset
        @return mMeasurementFrames Full measurement in float format
        """
        measurement_frames = []
        #pick a slice of expected size.
        offset_byte = self.RL_HEADER_SIZE_BYTES + frames_offset
        current_byte = self.RL_HEADER_SIZE_BYTES + frames_offset
        
        while (current_byte + self.ACCEL_SIZE_BYTES) <= (offset_byte + frames_len):
            last_byte = current_byte + self.ACCEL_SIZE_BYTES
            one_slice = self.raw_data[current_byte:last_byte]
            #decode and store this
            if one_slice == b'':
                return ("Acceleration emtpy")
            else:
                measurement_frames.append(self.decode_slice_data(one_slice, self.ACCEL_VALUES_SIZE))
                current_byte = last_byte #update index
            #logger.info('currentByte')#
        #print("Accelerometer mesurement", "Just added ", len(measurement_frames), 
        #        " frames to measurement")

        return measurement_frames

    def decode_temp_frames(self, frames_len, frames_offset):
        """!@brief Decodes all temperature frames

        @param[in] data_type Mesurement type
        @param[in] frames_len Mesurement length
        @param[in] frames_offset Mesurement offset
        @return measurement_frames Full temperature measurement in float format
        """
        measurement_frames = []
        #pick a slice of expected size.
        offset_byte = self.RL_HEADER_SIZE_BYTES + frames_offset
        current_byte = self.RL_HEADER_SIZE_BYTES + frames_offset

        while (current_byte + self.TEMP_SIZE_BYTES) <= (offset_byte + frames_len):
            last_byte = current_byte + self.TEMP_SIZE_BYTES
            one_slice = self.raw_data[current_byte:last_byte]
            #decode and store this
            measurement_frames.append(self.decode_slice_data(one_slice, self.TEMP_VALUES_SIZE))
            current_byte = last_byte #update index

        print("Temperature measurement", "Just added ", len(measurement_frames), 
                " frames to measurement")

        return measurement_frames

    #creates fast, slow, diff matrices from measurements (if they exist)
    def pre_process_matrices(self, measurement_frames):
        """!@brief Gives audio float arrays in numpy.ndarray format

        @param[in] measurement_frames Mesurement in float format
        @return microphone_0, microphone_1, microphone_2 The audio measurement by arrays 
        """
        if measurement_frames == None:
            return
        
        frame_count = len(measurement_frames)

        if frame_count < 1:
            return
        
        microphone_0 = np.zeros((frame_count, self.RL_BAND_COUNT))
        microphone_1 = np.zeros((frame_count, self.RL_BAND_COUNT))
        microphone_2 = np.zeros((frame_count, self.RL_BAND_COUNT))
        
        for f in range(frame_count):
            mf = measurement_frames[f]
            microphone_0[f] = mf[1][:self.RL_BAND_COUNT]
            microphone_1[f] = mf[2][:self.RL_BAND_COUNT]
            microphone_2[f] = mf[3][:self.RL_BAND_COUNT]
        
        return microphone_0, microphone_1, microphone_2

    def pre_process_accel(self, measurement_frames):
        """!@brief Gives accelerometer float arrays in numpy.ndarray format

        @param[in] measurement_frames Mesurement in float format
        @return matrix The accelerometer measurement by arrays 
        """
        if measurement_frames == None:
            return
        
        frame_count = len(measurement_frames)

        if frame_count < 1:
            return
        
        matrix = np.zeros((frame_count, self.ACCEL_VALUES_SIZE))
        
        for f in range(frame_count):
            mf = measurement_frames[f]
            matrix[f] = mf[0][:self.ACCEL_VALUES_SIZE]
        
        return matrix

    def pre_process_temp(self, measurement_frames):
        """!@brief Gives temperature float arrays in numpy.ndarray format

        @param[in] measurement_frames Mesurement in float format
        @return matrix The temperature measurement by arrays 
        """
        if measurement_frames == None:
            return
        
        frame_count = len(measurement_frames)

        if frame_count < 1:
            return
        
        matrix = np.zeros((frame_count, self.TEMP_VALUES_SIZE))
        
        for f in range(frame_count):
            mf = measurement_frames[f]
            matrix[f] = mf[0][:self.TEMP_VALUES_SIZE]
        
        return matrix
