//! PyO3 binding over fluxen's `acc`/`content` crates — reflux's side of the renderer wire.
//!
//! reflux speaks Python dicts at its handler boundary; the transport bytes are fluxen's `acc`
//! format (fluxen ADR 0080). This module converts the Python frame to fluxen's typed
//! `Vec<Content<Accrete>>` and lets the Rust encoder write the bytes, and decodes the uplink
//! `Outflow` back to a Python dict. No wire rule lives on the Python side any more.

use pyo3::exceptions::{PyTypeError, PyValueError};
use pyo3::prelude::*;
use pyo3::types::{PyBool, PyBytes, PyDict, PyFloat, PyInt, PyList, PyString, PyTuple};
use serde_json::{Map, Number, Value};

fn err(e: impl std::fmt::Display) -> PyErr {
    PyValueError::new_err(e.to_string())
}

fn py_to_value(obj: &Bound<'_, PyAny>) -> PyResult<Value> {
    if obj.is_none() {
        return Ok(Value::Null);
    }
    if let Ok(b) = obj.cast::<PyBool>() {
        return Ok(Value::Bool(b.is_true()));
    }
    if let Ok(i) = obj.cast::<PyInt>() {
        if let Ok(v) = i.extract::<i64>() {
            return Ok(Value::Number(Number::from(v)));
        }
        if let Ok(v) = i.extract::<u64>() {
            return Ok(Value::Number(Number::from(v)));
        }
        return Err(PyValueError::new_err("integer out of JSON range"));
    }
    if let Ok(f) = obj.cast::<PyFloat>() {
        let v = f.value();
        return Number::from_f64(v)
            .map(Value::Number)
            .ok_or_else(|| PyValueError::new_err("non-finite float in frame"));
    }
    if obj.is_instance_of::<PyString>() {
        return Ok(Value::String(obj.extract::<String>()?));
    }
    if let Ok(d) = obj.cast::<PyDict>() {
        let mut map = Map::new();
        for (k, v) in d.iter() {
            let key = k
                .extract::<String>()
                .map_err(|_| PyTypeError::new_err("frame map keys must be strings"))?;
            map.insert(key, py_to_value(&v)?);
        }
        return Ok(Value::Object(map));
    }
    if let Ok(l) = obj.cast::<PyList>() {
        let mut out = Vec::with_capacity(l.len());
        for item in l.iter() {
            out.push(py_to_value(&item)?);
        }
        return Ok(Value::Array(out));
    }
    if let Ok(t) = obj.cast::<PyTuple>() {
        let mut out = Vec::with_capacity(t.len());
        for item in t.iter() {
            out.push(py_to_value(&item)?);
        }
        return Ok(Value::Array(out));
    }
    Err(PyTypeError::new_err(format!(
        "frame contains a {} which is not a wire value",
        obj.get_type().name()?
    )))
}

fn value_to_py(py: Python<'_>, v: &Value) -> PyResult<Py<PyAny>> {
    Ok(match v {
        Value::Null => py.None(),
        Value::Bool(b) => PyBool::new(py, *b).to_owned().into_any().unbind(),
        Value::Number(n) => {
            if let Some(i) = n.as_i64() {
                i.into_pyobject(py)?.into_any().unbind()
            } else if let Some(u) = n.as_u64() {
                u.into_pyobject(py)?.into_any().unbind()
            } else {
                n.as_f64()
                    .unwrap_or(0.0)
                    .into_pyobject(py)?
                    .into_any()
                    .unbind()
            }
        }
        Value::String(s) => PyString::new(py, s).into_any().unbind(),
        Value::Array(items) => {
            let mut out = Vec::with_capacity(items.len());
            for item in items {
                out.push(value_to_py(py, item)?);
            }
            PyList::new(py, out)?.into_any().unbind()
        }
        Value::Object(map) => {
            let dict = PyDict::new(py);
            for (k, val) in map {
                dict.set_item(k, value_to_py(py, val)?)?;
            }
            dict.into_any().unbind()
        }
    })
}

/// Encode one action list (a Python list of dicts) as the `acc` binary frame.
#[pyfunction]
fn encode_frame<'py>(py: Python<'py>, actions: &Bound<'py, PyAny>) -> PyResult<Bound<'py, PyBytes>> {
    // The Python walk needs the GIL; the typed validation and the encoding do not.
    let value = py_to_value(actions)?;
    let bytes = py.detach(|| {
        let ops: Vec<content::Content<accrete::Accrete>> =
            serde_json::from_value(value).map_err(|e| err(format!("acc action list: {e}")))?;
        acc::encode_frame(&ops).map_err(err)
    })?;
    Ok(PyBytes::new(py, &bytes))
}

/// Decode one `acc` binary frame (an action list) back to Python dicts.
#[pyfunction]
fn decode_frame(py: Python<'_>, raw: &[u8]) -> PyResult<Py<PyAny>> {
    let value = py.detach(|| {
        let ops: Vec<content::Content<accrete::Accrete>> = acc::decode_frame(raw).map_err(err)?;
        serde_json::to_value(&ops).map_err(err)
    })?;
    value_to_py(py, &value)
}

/// Decode the renderer's acc uplink frame (`Outflow { dest, id?, data }`) to a Python dict.
#[pyfunction]
fn decode_outflow_frame(py: Python<'_>, raw: &[u8]) -> PyResult<Py<PyAny>> {
    let value = py.detach(|| {
        let out: content::Outflow = acc::decode_frame(raw).map_err(err)?;
        serde_json::to_value(&out).map_err(err)
    })?;
    value_to_py(py, &value)
}

/// First byte is the acc version byte. A JSON payload can never start with it, so the byte is
/// enough; the JSON sniff after it is kept for a caller that passed a leading-whitespace text blob
/// whose first byte happens to equal the version (no longer true at VERSION 11, harmless guard).
#[pyfunction]
fn looks_like_acc(raw: &[u8]) -> bool {
    if raw.first() != Some(&acc::VERSION) {
        return false;
    }
    let rest = &raw[1..];
    match rest
        .iter()
        .position(|b| !b.is_ascii_whitespace())
        .map(|i| rest[i])
    {
        Some(b'[') | Some(b'{') => false,
        _ => true,
    }
}

/// Decode one uplink frame from its wire bytes: acc (version byte) or JSON bytes.
#[pyfunction]
fn decode_uplink_bytes(py: Python<'_>, raw: &[u8]) -> PyResult<Py<PyAny>> {
    if looks_like_acc(raw) {
        return decode_outflow_frame(py, raw);
    }
    let value: Value = serde_json::from_slice(raw).map_err(err)?;
    if !value.is_object() {
        return Err(PyValueError::new_err("uplink frame is not an object"));
    }
    value_to_py(py, &value)
}


#[pymodule]
#[pyo3(name = "_acc")]
fn reflux_acc(module: &Bound<'_, PyModule>) -> PyResult<()> {
    module.add_function(wrap_pyfunction!(encode_frame, module)?)?;
    module.add_function(wrap_pyfunction!(decode_frame, module)?)?;
    module.add_function(wrap_pyfunction!(decode_outflow_frame, module)?)?;
    module.add_function(wrap_pyfunction!(looks_like_acc, module)?)?;
    module.add_function(wrap_pyfunction!(decode_uplink_bytes, module)?)?;
    Ok(())
}
