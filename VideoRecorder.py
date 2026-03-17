import cv2
import numpy as np
import ntplib
import time
import os
import json
from datetime import datetime

# 설정 파일 경로 및 기본값
CONFIG_FILE = "config.json"
DEFAULT_CONFIG = {
    "brightness": 50,
    "contrast": 10,
    "h_flip": 0,
    "preview_time": 1,
    "record_time": 1,
    "screenshot_time": 1
}

def load_config():
    config = DEFAULT_CONFIG.copy()
    if os.path.exists(CONFIG_FILE):
        try:
            with open(CONFIG_FILE, 'r', encoding='utf-8') as f:
                loaded = json.load(f)
                config.update(loaded)
        except Exception as e:
            print(f"설정 파일 로드 실패: {e}")
    return config

def save_config(config):
    try:
        with open(CONFIG_FILE, 'w', encoding='utf-8') as f:
            json.dump(config, f, indent=4)
    except Exception as e:
        print(f"설정 파일 저장 실패: {e}")

# 커스텀 UI 그려주는 헬퍼 함수 
def draw_check(img, pt, color=(0, 150, 0), thickness=2):
    """체크 모양(✓)을 그리는 함수"""
    x, y = pt
    cv2.line(img, (x-5, y+1), (x-2, y+5), color, thickness, cv2.LINE_AA)
    cv2.line(img, (x-2, y+5), (x+5, y-4), color, thickness, cv2.LINE_AA)

def draw_dotted_rect(img, pt1, pt2, color, thickness=1, gap=5):
    """점선 사각형을 그리는 함수"""
    x1, y1 = pt1
    x2, y2 = pt2
    for x in range(x1, x2, gap*2): cv2.line(img, (x, y1), (min(x+gap, x2), y1), color, thickness)
    for x in range(x1, x2, gap*2): cv2.line(img, (x, y2), (min(x+gap, x2), y2), color, thickness)
    for y in range(y1, y2, gap*2): cv2.line(img, (x1, y), (x1, min(y+gap, y2)), color, thickness)
    for y in range(y1, y2, gap*2): cv2.line(img, (x2, y), (x2, min(y+gap, y2)), color, thickness)

# 줌 / 패닝 제어를 위한 전역 상태 딕셔너리
pan_zoom_state = {
    'zoom': 1.0,
    'cx': 0.0,
    'cy': 0.0,
    'drag': False,
    'last_mx': 0,
    'last_my': 0,
    'width': 0,
    'height': 0
}

def mouse_callback(event, x, y, flags, param):
    state = param
    W = state['width']
    H = state['height']
    if W == 0 or H == 0:
        return
        
    if event == cv2.EVENT_MOUSEWHEEL:
        if flags > 0:
            zoom_factor = 1.1 # 확대
        else:
            zoom_factor = 1 / 1.1 # 축소
            
        old_z = state['zoom']
        new_z = old_z * zoom_factor
        new_z = max(1.0, min(new_z, 10.0))
        
        world_x = state['cx'] + (x - W / 2) / old_z
        world_y = state['cy'] + (y - H / 2) / old_z
        
        state['zoom'] = new_z
        
        state['cx'] = world_x - (x - W / 2) / new_z
        state['cy'] = world_y - (y - H / 2) / new_z
        
        view_w = W / new_z
        view_h = H / new_z
        state['cx'] = max(view_w / 2, min(state['cx'], W - view_w / 2))
        state['cy'] = max(view_h / 2, min(state['cy'], H - view_h / 2))
        
    elif event == cv2.EVENT_LBUTTONDOWN:
        state['drag'] = True
        state['last_mx'] = x
        state['last_my'] = y
        
    elif event == cv2.EVENT_MOUSEMOVE:
        if state['drag']:
            dx = x - state['last_mx']
            dy = y - state['last_my']
            z = state['zoom']
            
            state['cx'] -= dx / z
            state['cy'] -= dy / z
            
            view_w = W / z
            view_h = H / z
            state['cx'] = max(view_w / 2, min(state['cx'], W - view_w / 2))
            state['cy'] = max(view_h / 2, min(state['cy'], H - view_h / 2))
            
            state['last_mx'] = x
            state['last_my'] = y
            
    elif event == cv2.EVENT_LBUTTONUP:
        state['drag'] = False


def options_mouse_callback(event, x, y, flags, param):
    """옵션 창 전용 마우스 클릭 처리"""
    if event == cv2.EVENT_LBUTTONDOWN:
        # 커스텀 슬라이더 제어 (너비 확장 120 ~ 440)
        if 110 <= x <= 450 and 20 <= y <= 60:
            param['drag_b'] = True
            param['brightness'] = max(0, min(100, int((x - 120) / 320 * 100)))
        elif 110 <= x <= 450 and 70 <= y <= 110:
            param['drag_c'] = True
            param['contrast'] = max(1, min(30, int((x - 120) / 320 * 30)))
            
        # Horizontal Flip (라디오 버튼)
        elif 180 <= x <= 220 and 135 <= y <= 155:
            param['h_flip'] = 0
        elif 250 <= x <= 290 and 135 <= y <= 155:
            param['h_flip'] = 1
            
        # Preview Time (체크박스)
        elif 420 <= x <= 460 and 180 <= y <= 210:
            param['preview_time'] = 1 - param['preview_time']
            
        # Record Time (체크박스)
        elif 420 <= x <= 460 and 230 <= y <= 260:
            param['record_time'] = 1 - param['record_time']
            
        # Screenshot Time (체크박스)
        elif 420 <= x <= 460 and 280 <= y <= 310:
            param['screenshot_time'] = 1 - param['screenshot_time']
            
        # Save button (버튼)
        elif 185 <= x <= 295 and 340 <= y <= 380:
            param['saved'] = True

    elif event == cv2.EVENT_MOUSEMOVE:
        if param.get('drag_b', False):
            param['brightness'] = max(0, min(100, int((x - 120) / 320 * 100)))
        elif param.get('drag_c', False):
            param['contrast'] = max(1, min(30, int((x - 120) / 320 * 30)))

    elif event == cv2.EVENT_LBUTTONUP:
        param['drag_b'] = False
        param['drag_c'] = False


def get_time_offset():
    try:
        print("시간 서버(NTP)와 동기화를 시도합니다...")
        client = ntplib.NTPClient()
        response = client.request('pool.ntp.org', version=3, timeout=5)
        offset = response.tx_time - time.time()
        print(f"서버 시간 동기화 완료 (오프셋: {offset:.4f}초)")
        return offset
    except Exception as e:
        print(f"시간 서버 동기화 실패. 로컬 시스템 시간을 사용합니다. (사유: {e})")
        return 0

def nothing(x):
    pass

def main():
    cap = cv2.VideoCapture(0)
    
    if not cap.isOpened():
        print("Error: 웹캠을 열 수 없습니다.")
        return

    # 설정 불러오기
    config = load_config()

    time_offset = get_time_offset()

    width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
    height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
    fps = 30.0

    pan_zoom_state['width'] = width
    pan_zoom_state['height'] = height
    pan_zoom_state['cx'] = width / 2
    pan_zoom_state['cy'] = height / 2

    fourcc = cv2.VideoWriter_fourcc(*'mp4v')
    out = None

    record_dir = "records"
    screenshot_dir = "screenshot"
    
    if not os.path.exists(record_dir):
        os.makedirs(record_dir)
        
    if not os.path.exists(screenshot_dir):
        os.makedirs(screenshot_dir)

    window_name = 'Video Recorder Preview'
    cv2.namedWindow(window_name)
    cv2.setMouseCallback(window_name, mouse_callback, pan_zoom_state)
    
    options_win = 'Options'
    options_open = False
    
    # 옵션 창 임시 상태를 저장할 딕셔너리
    options_state = {}

    print("프로그램을 시작합니다.")
    print("--------------------------------------------------")
    print("[Space]  키 : 녹화 시작/중지 (저장 후 Preview 모드 전환)")
    print("[P]      키 : 녹화 일시정지 (PAUSE) / 일시정지 중 취소(저장 안 함)")
    print("[R]      키 : 일시정지 중 녹화 재개 (RESUME)")
    print("[S]      키 : 스크린샷(이미지 캡처)")
    print("[O]      키 : 옵션 창 열기/닫기 (필터 및 설정 관리)")
    print("[마우스] : 휠-확대/축소, 좌클릭-화면 끌어오기(패닝)")
    print("[ESC]    키 : 프로그램 종료")
    print("--------------------------------------------------")

    is_recording = False
    is_paused = False
    start_time_str = ""
    temp_filename = ""
    recording_active_start = 0.0
    recorded_seconds = 0.0

    while True:
        ret, frame = cap.read()
        if not ret:
            print("프레임을 읽을 수 없습니다.")
            break
            
        # ---------------- 옵션 제어 & 적용 설정 동기화 ----------------
        if not options_open:
            current_b = config['brightness']
            current_c = config['contrast']
            current_h_flip = config['h_flip']
            current_preview_time = config.get('preview_time', 1)
            current_record_time = config.get('record_time', 1)
            current_screenshot_time = config.get('screenshot_time', 1)
        else:
            try:
                # 사용자가 X 버튼으로 옵션을 닫았는지 확인
                if cv2.getWindowProperty(options_win, cv2.WND_PROP_VISIBLE) < 1:
                    options_open = False
                else:
                    # 실시간 적용 변수 매핑 (커스텀 슬라이더에서 값 가져옴)
                    current_b = options_state['brightness']
                    current_c = options_state['contrast']
                    current_h_flip = options_state['h_flip']
                    current_preview_time = options_state['preview_time']
                    current_record_time = options_state['record_time']
                    current_screenshot_time = options_state['screenshot_time']

                    # SAVE 버튼이 눌렸는지 확인
                    if options_state.get('saved', False):
                        config['brightness'] = current_b
                        config['contrast'] = current_c
                        config['h_flip'] = current_h_flip
                        config['preview_time'] = current_preview_time
                        config['record_time'] = current_record_time
                        config['screenshot_time'] = current_screenshot_time
                        save_config(config)
                        options_state['saved'] = False
                        options_open = False
                        try: cv2.destroyWindow(options_win)
                        except: pass
                        print("설정이 config.json에 저장되었습니다. 옵션 창을 닫습니다.")

                    if options_open:
                        # ---------------- 커스텀 옵션 UI 그리기 ----------------
                        opt_img = np.full((400, 480, 3), 240, dtype=np.uint8)
                        fnt = cv2.FONT_HERSHEY_SIMPLEX

                        # 점선 박스 생성 (슬라이더 그룹핑)
                        draw_dotted_rect(opt_img, (15, 20), (465, 120), (120, 120, 120), 1, 4)

                        # 커스텀 Brightness 슬라이더
                        cv2.putText(opt_img, "Brightness", (25, 45), fnt, 0.45, (0,0,0), 1, cv2.LINE_AA)
                        cv2.line(opt_img, (120, 40), (440, 40), (180, 180, 180), 4)
                        b_x = 120 + int(current_b / 100 * 320)
                        cv2.circle(opt_img, (b_x, 40), 7, (80, 80, 220), -1)

                        # 커스텀 Contrast 슬라이더
                        cv2.putText(opt_img, "Contrast", (25, 95), fnt, 0.45, (0,0,0), 1, cv2.LINE_AA)
                        cv2.line(opt_img, (120, 90), (440, 90), (180, 180, 180), 4)
                        c_x = 120 + int(current_c / 30 * 320)
                        cv2.circle(opt_img, (c_x, 90), 7, (80, 80, 220), -1)

                        # 1) H-Flip Radio 버튼 (체크 모양으로 시인성 강화)
                        cv2.putText(opt_img, "Horizontal Flip:", (20, 150), fnt, 0.55, (0,0,0), 1, cv2.LINE_AA)
                        
                        cv2.circle(opt_img, (200, 145), 8, (0,0,0), 1) # OFF 버튼
                        if current_h_flip == 0:
                            draw_check(opt_img, (200, 145), color=(0, 150, 0), thickness=2)
                        cv2.putText(opt_img, "OFF", (215, 150), fnt, 0.5, (0,0,0), 1, cv2.LINE_AA)
                        
                        cv2.circle(opt_img, (270, 145), 8, (0,0,0), 1) # ON 버튼
                        if current_h_flip == 1:
                            draw_check(opt_img, (270, 145), color=(0, 150, 0), thickness=2)
                        cv2.putText(opt_img, "ON", (285, 150), fnt, 0.5, (0,0,0), 1, cv2.LINE_AA)

                        # 2) 시간 표시 Checkbox (체크 모양 도입)
                        cv2.putText(opt_img, "Display system time on the real-time screen", (20, 200), fnt, 0.45, (0,0,0), 1, cv2.LINE_AA)
                        cv2.rectangle(opt_img, (430, 185), (450, 205), (0,0,0), 1)
                        if current_preview_time == 1:
                            draw_check(opt_img, (440, 195), color=(200, 0, 0), thickness=2)
                        
                        cv2.putText(opt_img, "Display system time on the recorded video", (20, 250), fnt, 0.45, (0,0,0), 1, cv2.LINE_AA)
                        cv2.rectangle(opt_img, (430, 235), (450, 255), (0,0,0), 1)
                        if current_record_time == 1:
                            draw_check(opt_img, (440, 245), color=(200, 0, 0), thickness=2)
                        
                        cv2.putText(opt_img, "Display system time on the screenshot", (20, 300), fnt, 0.45, (0,0,0), 1, cv2.LINE_AA)
                        cv2.rectangle(opt_img, (430, 285), (450, 305), (0,0,0), 1)
                        if current_screenshot_time == 1:
                            draw_check(opt_img, (440, 295), color=(200, 0, 0), thickness=2)

                        # 3) SAVE 버튼 그리기
                        btn_color = (200, 200, 200)
                        cv2.rectangle(opt_img, (185, 340), (295, 380), btn_color, -1)
                        cv2.rectangle(opt_img, (185, 340), (295, 380), (0,0,0), 1)
                        cv2.putText(opt_img, "SAVE", (218, 365), cv2.FONT_HERSHEY_DUPLEX, 0.6, (0,0,0), 1, cv2.LINE_AA)

                        cv2.imshow(options_win, opt_img)
            except cv2.error:
                options_open = False


        # ---------------- 영상 필터 적용 ----------------
        if current_h_flip == 1:
            frame = cv2.flip(frame, 1)

        alpha = current_c / 10.0
        beta = current_b - 50
        frame = cv2.convertScaleAbs(frame, alpha=alpha, beta=beta)

        # ---------------- 줌(Zoom) & 패닝(Pan) 적용 ----------------
        z = pan_zoom_state['zoom']
        cx = pan_zoom_state['cx']
        cy = pan_zoom_state['cy']
        
        if z > 1.0:
            view_w = int(width / z)
            view_h = int(height / z)
            
            x1 = int(cx - view_w / 2)
            y1 = int(cy - view_h / 2)
            
            x1 = max(0, min(x1, width - view_w))
            y1 = max(0, min(y1, height - view_h))
            
            cropped = frame[y1:y1+view_h, x1:x1+view_w]
            frame = cv2.resize(cropped, (width, height), interpolation=cv2.INTER_LINEAR)


        # ---------------- 텍스트 렌더링 설정 ----------------
        font = cv2.FONT_HERSHEY_SIMPLEX
        font_scale = 0.7
        thickness = 2

        current_time = time.time() + time_offset
        dt_object = datetime.fromtimestamp(current_time)
        time_str = dt_object.strftime('%Y-%m-%d %H:%M:%S')
        text_size, _ = cv2.getTextSize(time_str, font, font_scale, thickness)
        text_x = (width - text_size[0]) // 2

        # 1) 스크린샷 렌더링 프레임
        screenshot_frame = frame.copy()
        if current_screenshot_time == 1:
            cv2.putText(screenshot_frame, time_str, (text_x, 30), font, font_scale, (0, 0, 0), thickness + 2, cv2.LINE_AA)
            cv2.putText(screenshot_frame, time_str, (text_x, 30), font, font_scale, (255, 255, 255), thickness, cv2.LINE_AA)

        # 2) 녹화 렌더링 프레임
        record_frame = frame.copy()
        if current_record_time == 1:
            cv2.putText(record_frame, time_str, (text_x, 30), font, font_scale, (0, 0, 0), thickness + 2, cv2.LINE_AA)
            cv2.putText(record_frame, time_str, (text_x, 30), font, font_scale, (255, 255, 255), thickness, cv2.LINE_AA)

        # 3) 미리보기 렌더링 프레임
        display_frame = frame.copy()
        if current_preview_time == 1:
            cv2.putText(display_frame, time_str, (text_x, 30), font, font_scale, (0, 0, 0), thickness + 2, cv2.LINE_AA)
            cv2.putText(display_frame, time_str, (text_x, 30), font, font_scale, (255, 255, 255), thickness, cv2.LINE_AA)
            
        if is_recording:
            # 파일에 쓰기 (녹화본 영상에는 빨간원과 녹화 문구를 제외)
            if out is not None and not is_paused:
                out.write(record_frame)

            if not is_paused:
                current_elapsed = recorded_seconds + (time.time() - recording_active_start)
            else:
                current_elapsed = recorded_seconds

            # 미리보기에만 녹화 경과 시간 및 아이콘 표시 (크기를 줄이고 'O REC' 형태로 배치)
            h, rem = divmod(int(current_elapsed), 3600)
            m, s = divmod(rem, 60)
            rec_time_str = f"REC {h:02d}:{m:02d}:{s:02d}"
            
            rec_font_scale = 0.5
            rec_thickness = 1
            
            if not is_paused:
                # 빨간 원 아이콘 그리기 (왼쪽)
                cv2.circle(display_frame, (25, 23), 6, (0, 0, 255), -1)
                text_color = (0, 0, 255)

                # 하단 녹화 중 안내 문구
                rec_info_text = "[Space Bar] Save & Stop   [P] Pause"
                pt_size, _ = cv2.getTextSize(rec_info_text, font, 0.6, 2)
                pt_x = (width - pt_size[0]) // 2
                pt_y = height - 20
                cv2.putText(display_frame, rec_info_text, (pt_x, pt_y), font, 0.6, (0, 0, 0), 3, cv2.LINE_AA)
                cv2.putText(display_frame, rec_info_text, (pt_x, pt_y), font, 0.6, (0, 0, 255), 1, cv2.LINE_AA)
            else:
                # 일시정지 아이콘 (노란색 두 줄)
                cv2.rectangle(display_frame, (21, 18), (24, 28), (0, 255, 255), -1)
                cv2.rectangle(display_frame, (26, 18), (29, 28), (0, 255, 255), -1)
                text_color = (0, 255, 255)
                
                # 하단 일시정지 안내 문구
                pause_text = "[R] Resume   [Space Bar] Save & Stop   [P] Discard"
                pt_size, _ = cv2.getTextSize(pause_text, font, 0.6, 2)
                pt_x = (width - pt_size[0]) // 2
                pt_y = height - 20
                cv2.putText(display_frame, pause_text, (pt_x, pt_y), font, 0.6, (0, 0, 0), 3, cv2.LINE_AA)
                cv2.putText(display_frame, pause_text, (pt_x, pt_y), font, 0.6, (0, 255, 255), 1, cv2.LINE_AA)

            # REC 문구 및 타이머 그리기 (오른쪽으로 이어서)
            cv2.putText(display_frame, rec_time_str, (38, 28), font, rec_font_scale, (0, 0, 0), rec_thickness + 1, cv2.LINE_AA)
            cv2.putText(display_frame, rec_time_str, (38, 28), font, rec_font_scale, text_color, rec_thickness, cv2.LINE_AA)
        else:
            # Preview 모드 전용 하단 안내 문구
            preview_info = "[Space Bar] Record"
            prv_size, _ = cv2.getTextSize(preview_info, font, 0.6, 2)
            prv_x = (width - prv_size[0]) // 2
            prv_y = height - 20
            cv2.putText(display_frame, preview_info, (prv_x, prv_y), font, 0.6, (0, 0, 0), 3, cv2.LINE_AA)
            cv2.putText(display_frame, preview_info, (prv_x, prv_y), font, 0.6, (0, 255, 0), 1, cv2.LINE_AA)
            
            # Preview 모드 전용 왼쪽 상단 종료 안내 문구
            esc_info = "[Esc] Exit"
            cv2.putText(display_frame, esc_info, (20, 30), font, 0.5, (0, 0, 0), 3, cv2.LINE_AA)
            cv2.putText(display_frame, esc_info, (20, 30), font, 0.5, (255, 255, 255), 1, cv2.LINE_AA)

        # 공통: 우측 상단 옵션 안내 문구 (모든 모드에서 항상 표시)
        opt_info = "[O] Options"
        opt_size, _ = cv2.getTextSize(opt_info, font, 0.5, 2)
        opt_x = width - opt_size[0] - 20
        opt_y = 30
        cv2.putText(display_frame, opt_info, (opt_x, opt_y), font, 0.5, (0, 0, 0), 3, cv2.LINE_AA)
        cv2.putText(display_frame, opt_info, (opt_x, opt_y), font, 0.5, (255, 255, 255), 1, cv2.LINE_AA)

        cv2.imshow(window_name, display_frame)

        # 키 입력 대기 (1ms 단위)
        key = cv2.waitKey(1) & 0xFF
        
        if key == 27: # ESC 키
            if is_recording:
                end_time_str = datetime.fromtimestamp(time.time() + time_offset).strftime('%Y%m%d_%H%M%S')
                if out is not None:
                    out.release()
                    out = None
                final_filename = os.path.join(record_dir, f"{start_time_str}-{end_time_str}.mp4")
                if os.path.exists(temp_filename):
                    os.rename(temp_filename, final_filename)
                print(f"녹화 종료 완료 (파일 저장: {final_filename})")
                
            print("프로그램을 종료합니다.")
            break
            
        elif key == 32: # Space 키
            if is_recording:
                # 녹화 중 스페이스바: 저장 후 Preview 모드 전환 (일시정지 상태 포함)
                is_recording = False
                is_paused = False
                end_time_str = datetime.fromtimestamp(time.time() + time_offset).strftime('%Y%m%d_%H%M%S')
                if out is not None:
                    out.release()
                    out = None
                final_filename = os.path.join(record_dir, f"{start_time_str}-{end_time_str}.mp4")
                if os.path.exists(temp_filename):
                    os.rename(temp_filename, final_filename)
                print(f"녹화 중지 (저장 완료: {final_filename})")
            else:
                # Preview 모드에서 스페이스바: 녹화 시작
                is_recording = True
                is_paused = False
                start_time_str = datetime.fromtimestamp(time.time() + time_offset).strftime('%Y%m%d_%H%M%S')
                recording_active_start = time.time()
                recorded_seconds = 0.0
                temp_filename = os.path.join(record_dir, f"temp_{start_time_str}.mp4")
                out = cv2.VideoWriter(temp_filename, fourcc, fps, (width, height))
                print(f"녹화 시작 (임시 파일 생성 중...)")
                
        elif key == ord('p') or key == ord('P'): # P 키
            if is_recording and not is_paused:
                # 녹화 중 일시정지
                is_paused = True
                recorded_seconds += (time.time() - recording_active_start)
                print("녹화 일시정지 (PAUSED)")
            elif is_recording and is_paused:
                # 일시정지 중 P키: 저장하지 않고 취소 (버리기)
                is_recording = False
                is_paused = False
                if out is not None:
                    out.release()
                    out = None
                if os.path.exists(temp_filename):
                    os.remove(temp_filename)
                print("녹화 취소 - 저장하지 않고 Preview 모드로 전환")
                
        elif key == ord('r') or key == ord('R'): # R 키
            if is_recording and is_paused:
                # 일시정지 중 R키: 녹화 재개
                is_paused = False
                recording_active_start = time.time()
                print("녹화 재개 (RESUMED)")
                
        elif key == ord('s') or key == ord('S'): # S 키 (스크린샷 기능)
            screenshot_time_str = datetime.fromtimestamp(time.time() + time_offset).strftime('%Y%m%d_%H%M%S')
            img_name = os.path.join(screenshot_dir, f"screenshot_{screenshot_time_str}.png")
            cv2.imwrite(img_name, screenshot_frame)
            print(f"스크린샷 저장 완료: {img_name}")
            
        elif key == ord('o') or key == ord('O'): # O 키 (옵션 창 제어)
            options_open = not options_open
            if options_open:
                cv2.namedWindow(options_win)
                
                # 옵션 창 열릴 때 최신 config 상태 복사 및 드래그 상태 초기화
                options_state = {
                    'brightness': config['brightness'],
                    'contrast': config['contrast'],
                    'h_flip': config['h_flip'],
                    'preview_time': config.get('preview_time', 1),
                    'record_time': config.get('record_time', 1),
                    'screenshot_time': config.get('screenshot_time', 1),
                    'saved': False,
                    'drag_b': False,
                    'drag_c': False
                }
                # 옵션 창에 마우스 이벤트 등록 (라디오/체크박스/커스텀 슬라이더 제어 처리용)
                cv2.setMouseCallback(options_win, options_mouse_callback, options_state)
                print("옵션(Options) 창이 열렸습니다.")
            else:
                try: cv2.destroyWindow(options_win)
                except: pass
                print("옵션(Options) 창이 닫혔습니다.")

    cap.release()
    if out is not None:
        out.release()
    cv2.destroyAllWindows()

if __name__ == '__main__':
    main()
