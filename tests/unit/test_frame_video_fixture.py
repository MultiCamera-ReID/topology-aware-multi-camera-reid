import av
import pytest
from PIL import Image
from scripts.processing.frame_video_fixture import convert_frames


def test_bounded_frame_conversion_keeps_source_and_uses_fps(tmp_path):
    camera = tmp_path / "cam_0"
    camera.mkdir()
    for index in range(3):
        image = Image.new("RGB", (64, 48), color=(index * 50, 20, 40))
        image.save(camera / f"image_{index}.jpg")
    output = convert_frames(camera, tmp_path / "fixture.mp4", frame_count=3, fps=10)
    assert output.is_file()
    assert len(list(camera.glob("*.jpg"))) == 3
    with av.open(str(output)) as container:
        video = next(stream for stream in container.streams if stream.type == "video")
        assert str(video.average_rate) == "10"
        assert round(container.duration / av.time_base, 1) == 0.3
    with pytest.raises(FileExistsError):
        convert_frames(camera, output, frame_count=3, fps=10)
