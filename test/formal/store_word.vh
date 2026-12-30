            always @(posedge clk)
                if (f_known && f_address == ADDRESS)
                    assert(contents == f_value);
