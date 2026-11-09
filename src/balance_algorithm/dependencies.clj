(ns balance-algorithm.dependencies
  (:require [clojure.edn :as edn]
            [clojure.java.io :as io]
            [clojure.string :as str]))

(defn validate-graph [graph]
  (when-not (and (map? graph)
                 (every? #(and (string? %) (not (str/blank? %)))
                         (keys graph))
                 (every? #(and (set? %) (every? string? %)) (vals graph)))
    (throw (ex-info "The graph must map non-blank function names to sets of function names."
                    {})))
  (doseq [callee (mapcat val graph)]
    (when-not (contains? graph callee)
      (throw (ex-info "Every called function must also be defined as a graph key."
                      {:function callee}))))
  graph)

(defn reverse-graph [graph]
  (reduce-kv
   (fn [reversed caller callees]
     (reduce (fn [result callee]
               (update result callee conj caller))
             reversed
             callees))
   (zipmap (keys graph) (repeat #{}))
   graph))

(defn affected-functions [graph changed-function]
  (validate-graph graph)
  (when-not (contains? graph changed-function)
    (throw (ex-info "The changed function is not present in the graph."
                    {:function changed-function})))
  (let [reversed (reverse-graph graph)]
    (loop [queue (conj clojure.lang.PersistentQueue/EMPTY changed-function)
           visited #{changed-function}
           affected []]
      (if (empty? queue)
        affected
        (let [current (peek queue)
              callers (sort (remove visited (get reversed current)))]
          (recur (into (pop queue) callers)
                 (into visited callers)
                 (into affected callers)))))))

(defn dependency-score [graph affected]
  (if (<= (count graph) 1)
    0.0
    (* 100.0 (/ (count affected) (dec (count graph))))))

(defn python-command []
  (or (System/getenv "GAMECHANGE_PYTHON")
      (some #(when (.isFile (io/file %)) %)
            [".venv/bin/python" ".venv/Scripts/python.exe"])
      "python3"))

(defn analyze-project [path]
  (let [command [(python-command) "scripts/gdscript_graph.py" path]
        builder (ProcessBuilder. ^java.util.List command)
        process (try
                  (.start (.redirectErrorStream builder true))
                  (catch java.io.IOException error
                    (throw (ex-info "Could not start Python. Install requirements.txt in .venv or set GAMECHANGE_PYTHON."
                                    {:path path} error))))
        output (with-open [stream (.getInputStream process)]
                 (slurp stream :encoding "UTF-8"))
        exit (.waitFor process)]
    (when-not (zero? exit)
      (throw (ex-info (str "GDScript analysis failed. Install requirements.txt in .venv.\n"
                           (str/trim output))
                      {:path path :exit exit})))
    (let [result (edn/read-string output)]
      (validate-graph (:graph result))
      result)))
