from functools import lru_cache


@lru_cache(maxsize=1)
def runtime():
    import onnxruntime as ort
    from tokenizers import Tokenizer

    tokenizer = Tokenizer.from_file(".models/tokenizer.json")
    tokenizer.enable_truncation(max_length=256)
    tokenizer.enable_padding()
    options = ort.SessionOptions()
    options.intra_op_num_threads = 2
    return tokenizer, ort.InferenceSession(
        ".models/model_quint8_avx2.onnx", options, providers=["CPUExecutionProvider"]
    )


@lru_cache(maxsize=1024)
def encode(text):
    import numpy as np

    tokenizer, model = runtime()
    t = tokenizer.encode(text)
    inputs = {
        "input_ids": t.ids,
        "attention_mask": t.attention_mask,
        "token_type_ids": t.type_ids,
    }
    hidden = model.run(
        None,
        {
            k.name: np.array([inputs[k.name]], dtype=np.int64)
            for k in model.get_inputs()
        },
    )[0]
    return hidden[0].mean(axis=0).tolist()
