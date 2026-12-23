from rainy75v2_monitor.collectors.lhm import parse_lhm_tree


def test_parse_lhm_tree_extracts_cpu_gpu_ram():
    sample = {
        "Text": "Computer",
        "Children": [
            {
                "Text": "AMD Ryzen 7 7800X3D",
                "ImageURL": "images_icon/cpu.png",
                "Children": [
                    {
                        "Text": "Load",
                        "Children": [
                            {"Text": "CPU Total", "Value": "42,5 %", "Children": []},
                        ],
                    },
                    {
                        "Text": "Powers",
                        "Children": [
                            {"Text": "Package", "Value": "61.4 W", "Children": []},
                        ],
                    },
                    {
                        "Text": "Temperatures",
                        "Children": [
                            {"Text": "Core (Tctl/Tdie)", "Value": "68.2 °C", "Children": []},
                        ],
                    },
                ],
            },
            {
                "Text": "NVIDIA GeForce RTX 4070",
                "ImageURL": "images_icon/nvidia.png",
                "Children": [
                    {
                        "Text": "Load",
                        "Children": [
                            {"Text": "GPU Core", "Value": "81.0 %", "Children": []},
                        ],
                    },
                    {
                        "Text": "Powers",
                        "Children": [
                            {"Text": "GPU Package", "Value": "148.5 W", "Children": []},
                        ],
                    },
                    {
                        "Text": "Temperatures",
                        "Children": [
                            {"Text": "GPU Core", "Value": "65.0 °C", "Children": []},
                        ],
                    },
                ],
            },
            {
                "Text": "Generic Memory",
                "ImageURL": "images_icon/ram.png",
                "Children": [
                    {
                        "Text": "Load",
                        "Children": [
                            {"Text": "Memory", "Value": "58.1 %", "Children": []},
                        ],
                    },
                    {
                        "Text": "Data",
                        "Children": [
                            {"Text": "Memory Used", "Value": "18.6 GB", "Children": []},
                        ],
                    },
                ],
            },
        ],
    }

    parsed = parse_lhm_tree(sample)
    assert parsed["cpu_pct"] == 42.5
    assert parsed["cpu_power_w"] == 61.4
    assert parsed["cpu_temp_c"] == 68.2
    assert parsed["gpu_pct"] == 81.0
    assert parsed["gpu_power_w"] == 148.5
    assert parsed["gpu_temp_c"] == 65.0
    assert parsed["ram_pct"] == 58.1
    assert parsed["ram_used_gb"] == 18.6
